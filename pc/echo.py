"""Use a Windows speaker loopback as the far-end signal for WebRTC AEC."""
import audioop
from array import array
from collections import deque
import time

from audio import CHANNELS, RATE, SAMPLES, SILENCE, cable

DEFAULT = "Windows default"
REFERENCE_SILENCE = bytes(SAMPLES * 2)


def choose_reference(host, speaker):
    """Only capture a render endpoint. Never fall back to a microphone."""
    if speaker == DEFAULT:
        # PyAudioWPatch's default loopback helper accepts substring matches.
        # "Speakers HDMI" must never be opened for a default named "Speakers".
        speaker = host.get_default_wasapi_device(d_out=True)["name"]
    matches = [d for d in host.get_loopback_device_info_generator()
               if d["name"].removesuffix(" [Loopback]") == speaker]
    if len(matches) != 1:
        raise ValueError("Select an available speaker or click Refresh.")
    device = matches[0]
    if not device or not device["isLoopbackDevice"] or cable(device["name"]):
        raise ValueError("Pick your actual speakers instead of the virtual cable.")
    return device


class Echo:
    """The GUI owns the stream. Only the phone thread calls the WebRTC filter."""
    def __init__(self):
        self.processors = self._processors()
        # Short bounded buffer absorbs Wi-Fi bursts. Never wait for playback
        # (WASAPI can stop delivering frames when all programs are silent).
        self.frames = deque(maxlen=8)
        self.partial = bytearray()
        self.resampler = None
        self.error = None
        self.host = self.stream = None
        self.last_sound = -100.0
        self.name = ""

    @staticmethod
    def _processors():
        # Load the optional native libraries only when the user turns AEC on.
        from aec_audio_processing import AudioProcessor
        # This WebRTC binding processes signed PCM16. Use two independent
        # mono paths with the same speaker reference to avoid an internal
        # downmix. Only enabling this filter introduces a PCM16 conversion.
        processors = []
        for _ in range(CHANNELS):
            processor = AudioProcessor(enable_aec=True, enable_ns=False,
                                       enable_agc=False, enable_vad=False)
            processor.set_stream_format(RATE, 1)
            processor.set_reverse_stream_format(RATE, 1)
            processors.append(processor)
        return processors

    def reset(self):
        # WebRTC keeps a delay line containing previous microphone samples.
        # Release it immediately. Defer allocation until audio resumes.
        self.processors = None
        self.frames.clear()

    def start(self, speaker):
        import pyaudiowpatch as pa
        self.host = pa.PyAudio()
        try:
            device = choose_reference(self.host, speaker)
            self.name = device["name"].removesuffix(" [Loopback]")
            self.rate = int(device["defaultSampleRate"])
            self.channels = device["maxInputChannels"]
            if not self.channels or self.rate < 8000:
                raise ValueError("This speaker format is unavailable.")

            def receive(data, count, timing, flags):
                try:
                    self.feed(data)
                    return None, pa.paContinue
                except Exception as exc:
                    self.error = str(exc) or "The speaker stream stopped."
                    return None, pa.paAbort

            self.stream = self.host.open(format=pa.paInt16, channels=self.channels,
                                         rate=self.rate, input=True,
                                         input_device_index=device["index"],
                                         frames_per_buffer=self.rate // 100,
                                         stream_callback=receive)
        except Exception:
            self.close()
            raise

    def feed(self, pcm):
        """Convert speaker audio to a 48 kHz mono PCM16 reference for WebRTC."""
        if self.channels == 2:
            pcm = audioop.tomono(pcm, 2, .5, .5)
        elif self.channels > 2:
            # Include the dialogue channel on surround systems.
            data = array("h", pcm)
            n = self.channels
            pcm = array("h", (sum(data[i:i+n]) // n for i in range(0, len(data), n))).tobytes()
        if self.rate != RATE:
            pcm, self.resampler = audioop.ratecv(pcm, 2, 1, self.rate, RATE, self.resampler)
        if pcm and audioop.max(pcm, 2) > 8:
            self.last_sound = time.monotonic()
        self.partial.extend(pcm)
        size = SAMPLES * 2
        while len(self.partial) >= size:
            self.frames.append(bytes(self.partial[:size]))
            del self.partial[:size]

    def process(self, mic):
        if self.error:
            return mic
        try:
            reference = self.frames.popleft()
        except IndexError:
            reference = REFERENCE_SILENCE
        try:
            if self.processors is None:
                self.processors = self._processors()
            samples = array("f", mic)
            for i, processor in enumerate(self.processors):
                processor.process_reverse_stream(reference)
                # Initial delay hint. WebRTC adapts to the speaker, room and Wi-Fi.
                processor.set_stream_delay(60)
                pcm = array("h", (max(-32768, min(32767, round(x * 32768)))
                                  for x in samples[i::CHANNELS]))
                result = processor.process_stream(pcm.tobytes())
                if len(result) != len(REFERENCE_SILENCE):
                    raise ValueError("Unexpected echo filter output size.")
                samples[i::CHANNELS] = array("f", (x / 32768 for x in array("h", result)))
            # Preserve exact digital mutes even while the canceller adapts.
            return SILENCE if mic == SILENCE else samples.tobytes()
        except Exception as exc:
            # Leave speech flowing if a device or processing library fails.
            self.error = str(exc) or "Echo cancellation stopped."
            return mic

    def close(self):
        if self.stream:
            try:
                self.stream.close()
            except OSError:
                pass
            self.stream = None
        if self.host:
            self.host.terminate()
            self.host = None
        self.frames.clear()
        self.partial.clear()
