# Helping with AirMic

Start with the [build instructions](BUILD.md) and [audio path](docs/DESIGN.md). Changes that affect setup, permissions or routing should include a user guide update and a test or a device check others can repeat.

## Report a problem without sharing audio

Include both versions, Windows build, Android version, phone model, selected microphone type and the first place the signal disappears. Tell us which meters move, whether the phone is muted and what the target app uses as its microphone. For echo, specify the playback device and whether headphones change the result.

Redact pairing and download codes, stream URLs, device names, network details and any personal information. A synthetic tone or a written description is usually enough. If you find a security issue, use the project's private reporting channel when available. Keep details out of public issues until a maintainer can coordinate a fix.

## Review a translation

Choose a task such as pairing, selecting earbuds or stopping from a locked screen. Try it without consulting the English guide. If a button feels odd, give the language and region, the screen, the current wording and what you would expect to see there. Mention text cutoff and whether you used a larger font. Screenshots should exclude all access codes.

- Windows uses [message rows](pc/translations.py) in [language order](pc/i18n.py). Preserve format fields and keep UI wording separate from system device names.
- Android uses [string resources](android/res/values/strings.xml). Keep positional placeholders, escapes and units intact. Test the notification and its actions as well as the main activity.
- Update the corresponding [installation guide](docs/install/README.md) when a button changes. Keep the product name, filenames, URLs and real device names recognizable. For Arabic and Urdu check direction, digits, mixed-script text and navigation.
- State which translations were reviewed by a fluent speaker. An automated check can catch missing strings and broken placeholders but cannot assess idiom.

## Before a release

- [ ] Build both applications from a fresh source archive and run all checks in [BUILD.md](BUILD.md).
- [ ] Verify signing identity, update over the previous APK, compare the embedded APK byte for byte and hash the final files.
- [ ] Test a fresh installation on a second PC and phone. Confirm a recording in a real call app and check system playback defaults before and after USB attachment and removal. Follow the [USB release steps](docs/DRIVER.md#before-publishing-the-usb-build) when including the helper.
- [ ] Test mute, stop, headset unplugging, screen lock, language changes, reconnection, echo with loudspeakers and stream-only mode. Record emulator and physical-device results separately.
- [ ] Review third-party terms and notices, dependency changes and the AI disclosure. Check public naming, Android package identity and release signing strategy before store submission.
- [ ] Review the archive file list. Exclude signing material, private IPs, real QR codes, recordings, virtual environments, build products, third-party installers and test devices. Publish only after review.
