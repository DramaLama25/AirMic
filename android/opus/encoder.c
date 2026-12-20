/* Only the Android encoder is native. The Java sender owns one encoder
 * per session and serializes all access, including reset and shutdown. */
#include <jni.h>
#include <stdint.h>
#include <opus.h>

#define FRAMES 480
#define CHANNELS 2
#define PACKET 160

JNIEXPORT jlong JNICALL
Java_local_airmic_phone_OpusEncoder_create(JNIEnv *env, jclass type) {
    int error;
    OpusEncoder *state = opus_encoder_create(48000, CHANNELS, OPUS_APPLICATION_AUDIO, &error);
    if (!state) return 0;
    if (opus_encoder_ctl(state, OPUS_SET_BITRATE(128000)) != OPUS_OK ||
        opus_encoder_ctl(state, OPUS_SET_VBR(0)) != OPUS_OK ||
        opus_encoder_ctl(state, OPUS_SET_FORCE_CHANNELS(2)) != OPUS_OK ||
        opus_encoder_ctl(state, OPUS_SET_COMPLEXITY(6)) != OPUS_OK) {
        opus_encoder_destroy(state);
        return 0;
    }
    return (jlong)(intptr_t)state;
}

JNIEXPORT jboolean JNICALL
Java_local_airmic_phone_OpusEncoder_encodeFrame(JNIEnv *env, jclass type, jlong handle,
                                               jbyteArray pcm, jbyteArray result, jboolean reset) {
    OpusEncoder *state = (OpusEncoder *)(intptr_t)handle;
    /* All supported Android ABIs use little-endian IEEE Float32. Keep JNI
       copies on the stack, so native code retains no Java array pointers. */
    float input[FRAMES * CHANNELS];
    unsigned char encoded[PACKET];
    if (!state || !pcm || !result ||
        (*env)->GetArrayLength(env, pcm) != sizeof(input) ||
        (*env)->GetArrayLength(env, result) != PACKET) return JNI_FALSE;
    if (reset && opus_encoder_ctl(state, OPUS_RESET_STATE) != OPUS_OK) return JNI_FALSE;
    (*env)->GetByteArrayRegion(env, pcm, 0, sizeof(input), (jbyte *)input);
    if ((*env)->ExceptionCheck(env)) return JNI_FALSE;
    if (opus_encode_float(state, input, FRAMES, encoded, PACKET) != PACKET) return JNI_FALSE;
    (*env)->SetByteArrayRegion(env, result, 0, PACKET, (jbyte *)encoded);
    return !(*env)->ExceptionCheck(env);
}

JNIEXPORT void JNICALL
Java_local_airmic_phone_OpusEncoder_destroy(JNIEnv *env, jclass type, jlong handle) {
    if (handle) opus_encoder_destroy((OpusEncoder *)(intptr_t)handle);
}
