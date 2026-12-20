# AirMic Studio · Windows 0.4.2 / Android 0.4.1

[English](#en) · [简体中文](#zh) · [हिन्दी](#hi) · [Español](#es) · [العربية](#ar) · [Français](#fr) · [বাংলা](#bn) · [Português do Brasil](#pt) · [Русский](#ru) · [اردو](#ur) · [Bahasa Indonesia](#id)

<a id="en"></a>

## English

**Private test only.** Do not redistribute this build. Its virtual microphone uses the shared [USB test VID/PID 1209:0002](https://pid.codes/1209/0002/), which is reserved for internal testing.

1. Open `AirMic-Studio.exe` on Windows and install `AirMic-Studio.apk` on Android. Use 0.4.2 on Windows and 0.4.1 on Android. Connect both devices to the same trusted network. The PC starts with playback off.
   - To get the APK, connect both devices to the same trusted Wi-Fi and click **Get Android app** on Windows. Within 5 minutes, scan the download QR code with your phone’s usual camera app. After installation, click **Back to pairing** on Windows.
   - To show either QR code full screen, click the four-corner icon or the code itself, or press `F11`. Press `Esc` to return.
2. **Optional Windows microphone.** If USBip is missing on Windows x64, stop file transfers first. USB devices, including external drives, may reconnect. Click **Set up USB mic** and confirm the download of USBip 0.9.8.1. Approve the installer as administrator, then restart Windows manually and reopen Studio. Skip this step for WAV.
3. **Pair.** Keep the unpaired phone app in the foreground. It searches for 20 seconds. Tap your PC and compare **both the PC ID and the six-digit code** on both screens. Only if both match, tap **OK** on the phone and click **Allow** on Windows. Otherwise click **Decline**. Alternatively, use Studio on your phone to scan the pairing QR code on the PC.
4. Tap **Start microphone** on the phone and allow microphone access. For calls, click **Use as USB mic** on Windows and select **Line (AirMic Studio)** as the input in your calling app. Keep your usual speakers. Tap **Stop** on the phone to release the microphone.

Leave **Mono input** off so Studio checks each mic for stereo. If the channels match, both carry the same mono audio. With Opus off, choose PCM16, PCM24 or Float32 at 48 kHz under **Mic settings** → **Stream bit depth**.

On Windows, DeepFilterNet noise reduction and the 90 Hz low cut are on by default. RTT measures the network round trip between phone and PC. Studio measures packet loss only with Opus.

For local WAV audio without a driver, click **Copy local stream URL** and open the link in OBS or VLC on the same PC.

<a id="zh"></a>

## 简体中文

**仅限内部测试，请勿分发此版本。** 虚拟麦克风使用的 [USB 标识 1209:0002](https://pid.codes/1209/0002/) 是共用的测试标识。

1. 在 Windows 上运行 `AirMic-Studio.exe`，在安卓手机上安装 `AirMic-Studio.apk`。电脑端用 0.4.2，安卓端用 0.4.1。请将两台设备连到同一个可信网络。电脑默认不播放麦克风的声音。
   - 如需下载安装包，让手机和电脑连上同一个可信的 Wi-Fi，在 Windows 上点 **获取安卓应用**。请在 5 分钟内用手机自带的相机扫描下载二维码。安装后，在电脑上点 **返回配对**。
   - 两个二维码都能全屏显示。点击四角展开图标或二维码，也可以按 `F11`。按 `Esc` 返回。
2. **可选，设置 Windows 麦克风。** 如果 Windows x64 上还没有 USBip，请先停止文件传输。外接硬盘等 USB 设备可能会断开后重新连接。点击 **设置 USB 麦克风**，确认下载 USBip 0.9.8.1，授权安装程序以管理员身份运行。安装完成后，手动重启 Windows，再打开 Studio。只用 WAV 音频流可跳过此步。
3. **配对。** 未配对时，让手机上的 Studio 保持在前台，它会搜索 20 秒。点选这台电脑，核对两个屏幕上的 **电脑 ID 和六位验证码**。两项都一致时，先在手机上点 **确定**，再在 Windows 上点 **允许**。如有不符，请点 **拒绝**。也可以用手机上的 Studio 扫描电脑上的配对二维码。
4. 在手机上点 **开启麦克风**，允许访问麦克风。通话时，在 Windows 上点 **用作 USB 麦克风**，然后在通话应用里将输入设备设为 **Line (AirMic Studio)**。扬声器保持原样。用完后，在手机上点 **停止** 即可释放麦克风。

关闭 **单声道输入**，Studio 会自动检测每个麦克风的立体声输入。若左右声道相同，两个声道就传输相同的单声道音频。关闭 Opus 后，可在 **麦克风设置** → **传输位深** 中选择 PCM16、PCM24 或 Float32，采样率均为 48 kHz。

Windows 端默认开启 DeepFilterNet 降噪和 90 Hz 低切滤波器。RTT 表示数据在手机和电脑之间往返一次所需的时间。仅使用 Opus 时才会测量丢包率。

如需免驱动的本地 WAV 音频流，点 **复制本地流地址**，在同一台电脑上的 OBS 或 VLC 中打开。

<a id="hi"></a>

## हिन्दी

**सिर्फ़ निजी परीक्षण के लिए। इस बिल्ड को किसी और को न दें।** इसके वर्चुअल माइक की [USB आईडी 1209:0002](https://pid.codes/1209/0002/) कई प्रोजेक्ट इस्तेमाल करते हैं। यह सिर्फ़ आंतरिक परीक्षण के लिए है।

1. Windows पर `AirMic-Studio.exe` खोलें और Android पर `AirMic-Studio.apk` इंस्टॉल करें। Windows पर 0.4.2 और Android पर 0.4.1 इस्तेमाल करें। दोनों डिवाइस को एक ही भरोसेमंद नेटवर्क से जोड़ें। शुरुआत में कंप्यूटर के स्पीकर पर माइक की आवाज़ नहीं आती।
   - APK डाउनलोड करने के लिए दोनों डिवाइस को एक ही भरोसेमंद वाई-फ़ाई से जोड़ें और Windows पर **Android ऐप पाएँ** पर क्लिक करें। 5 मिनट के अंदर फ़ोन के कैमरा ऐप से डाउनलोड का QR कोड स्कैन करें। इंस्टॉल करने के बाद कंप्यूटर पर **वापस जाएँ** पर क्लिक करें।
   - किसी भी QR कोड को पूरी स्क्रीन पर देखने के लिए चार कोनों वाले आइकन या कोड पर क्लिक करें या `F11` दबाएँ। लौटने के लिए `Esc` दबाएँ।
2. **Windows में माइक सेट अप करना वैकल्पिक है।** अगर Windows x64 पर USBip नहीं है, तो पहले फ़ाइल ट्रांसफ़र रोक दें। बाहरी ड्राइव समेत USB डिवाइस का कनेक्शन टूटकर फिर जुड़ सकता है। **USB माइक सेट अप करें** पर क्लिक करें और USBip 0.9.8.1 डाउनलोड करने की अनुमति दें। इंस्टॉलर को एडमिन की अनुमति दें। इंस्टॉलेशन के बाद खुद Windows रीस्टार्ट करें और Studio दोबारा खोलें। सिर्फ़ WAV के लिए यह चरण छोड़ दें।
3. **पेयर करें।** अगर फ़ोन अभी पेयर नहीं है, तो Studio को स्क्रीन पर खुला रखें। यह 20 सेकंड तक कंप्यूटर खोजेगा। अपने कंप्यूटर के नाम पर टैप करें। दोनों स्क्रीन पर **कंप्यूटर की आईडी और छह अंकों का कोड** मिलाएँ। दोनों सही हों तभी फ़ोन पर **ठीक है** और फिर Windows पर **अनुमति दें** चुनें। फ़र्क़ दिखे तो **मना करें** चुनें। आप फ़ोन पर Studio से कंप्यूटर का पेयरिंग QR कोड भी स्कैन कर सकते हैं।
4. फ़ोन पर **माइक चालू करें** पर टैप करें और माइक की अनुमति दें। कॉल के लिए Windows पर **USB माइक चालू करें** चुनें और कॉल ऐप में इनपुट के लिए **Line (AirMic Studio)** चुनें। स्पीकर वही रखें। माइक का इस्तेमाल रोकने के लिए फ़ोन पर **बंद करें** दबाएँ।

**मोनो इनपुट** बंद रखें। Studio हर माइक के लिए स्टीरियो की जाँच अपने आप करता है। दोनों चैनल एक जैसे हों तो दोनों पर वही मोनो ऑडियो जाता है। Opus बंद होने पर **माइक की सेटिंग** → **स्ट्रीम की बिट डेप्थ** में PCM16, PCM24 या Float32 चुनें। सैंपल रेट 48 kHz है।

Windows पर शोर घटाने के लिए DeepFilterNet और 90 Hz का लो कट फ़िल्टर पहले से चालू हैं। RTT बताता है कि डेटा को फ़ोन और कंप्यूटर के बीच आने-जाने में कितना समय लगता है। पैकेट लॉस सिर्फ़ Opus के साथ मापा जाता है।

बिना ड्राइवर के WAV सुनने के लिए **स्थानीय स्ट्रीम का URL कॉपी करें** चुनें और उसी कंप्यूटर पर OBS या VLC में लिंक खोलें।

<a id="es"></a>

## Español

**Solo para pruebas privadas. No distribuyas esta versión.** El micrófono virtual usa el [identificador USB 1209:0002](https://pid.codes/1209/0002/), compartido y reservado para pruebas internas.

1. Abre `AirMic-Studio.exe` en Windows e instala `AirMic-Studio.apk` en Android. Usa la versión 0.4.2 en Windows y la 0.4.1 en Android. Conecta ambos dispositivos a la misma red de confianza. Al iniciar, el PC no reproduce el sonido del micrófono.
   - Para descargar el APK, conecta ambos dispositivos a la misma wifi de confianza y haz clic en **Descargar para Android** en Windows. Tienes 5 minutos para escanear el QR de descarga con la cámara habitual del teléfono. Tras instalar la app, haz clic en **Volver al QR** en el PC.
   - Para ver cualquiera de los dos QR a pantalla completa, haz clic en el icono de las cuatro esquinas o en el propio código, o pulsa `F11`. Pulsa `Esc` para volver.
2. **Micrófono de Windows opcional.** Si falta USBip en Windows x64, detén las transferencias de archivos. Los dispositivos USB, incluidos los discos externos, podrían desconectarse y volver a conectarse. Pulsa **Configurar micrófono USB** y autoriza la descarga de USBip 0.9.8.1. Dale permisos de administrador al instalador. Al terminar, reinicia Windows manualmente y vuelve a abrir Studio. Para usar WAV, omite este paso.
3. **Vincula el teléfono.** Si aún no está vinculado, mantén Studio en primer plano mientras busca durante 20 segundos. Toca tu PC en la lista. Compara **el ID del PC y el código de seis dígitos** en ambas pantallas. Solo si los dos coinciden, pulsa **Aceptar** en el teléfono y luego **Permitir** en Windows. Si hay alguna diferencia, pulsa **Rechazar**. También puedes usar Studio en el teléfono para escanear el QR de vinculación del PC.
4. Pulsa **Activar micrófono** en el teléfono y permite el acceso. Para llamadas, elige **Usar como micrófono USB** en Windows y selecciona **Line (AirMic Studio)** como entrada en la app de llamadas. Conserva tus altavoces habituales. Pulsa **Detener** en el teléfono para dejar de usar el micrófono.

Deja **Entrada mono** desactivada para que Studio compruebe si cada micrófono capta en estéreo. Si los canales coinciden, ambos reciben el mismo sonido mono. Con Opus desactivado, elige PCM16, PCM24 o Float32 a 48 kHz en **Ajustes del micrófono** → **Profundidad de bits de la transmisión**.

En Windows, la reducción de ruido con DeepFilterNet y el corte de graves a 90 Hz están activados de forma predeterminada. El RTT mide el tiempo de ida y vuelta de los datos entre el teléfono y el PC. La pérdida de paquetes solo se mide con Opus.

Para recibir WAV sin instalar el controlador, pulsa **Copiar URL del flujo local** y abre el enlace en OBS o VLC en ese PC.

<a id="ar"></a>

## العربية

**للاختبار الخاص فقط. لا توزّع هذا الإصدار.** يستخدم الميكروفون الافتراضي [معرّف USB المشترك 1209:0002](https://pid.codes/1209/0002/) المخصّص للاختبارات الداخلية.

1. افتح `AirMic-Studio.exe` على Windows وثبّت `AirMic-Studio.apk` على هاتف Android. استخدم الإصدار 0.4.2 على Windows والإصدار 0.4.1 على Android. وصّل الجهازين بالشبكة الموثوقة نفسها. عند بدء التشغيل، لن تسمع صوت الميكروفون عبر مكبّرات الكمبيوتر.
   - لتنزيل ملف APK، وصّل الجهازين بشبكة Wi-Fi موثوقة واحدة وانقر على **تنزيل تطبيق أندرويد** في Windows. امسح رمز QR للتنزيل بكاميرا الهاتف العادية خلال 5 دقائق. بعد التثبيت، انقر على **العودة للإقران** على الكمبيوتر.
   - لعرض أيّ من الرمزين بملء الشاشة، انقر على أيقونة الزوايا الأربع أو على الرمز نفسه، أو اضغط على `F11`. للعودة، اضغط على `Esc`.
2. **إعداد ميكروفون Windows اختياري.** إذا لم يكن USBip مثبّتًا على Windows x64، فأوقف نقل الملفات أولًا. قد ينقطع اتصال أجهزة USB، بما فيها وحدات التخزين الخارجية، ثم يعود. انقر على **إعداد ميكروفون USB** ووافق على تنزيل USBip 0.9.8.1. امنح برنامج التثبيت صلاحيات المسؤول، ثم أعد تشغيل Windows يدويًا وافتح Studio من جديد. يمكنك تخطّي هذه الخطوة إذا اخترت بث WAV.
3. **الاقتران.** إذا لم تقرن الهاتف بعد، فأبقِ Studio مفتوحًا أمامك على الهاتف أثناء البحث الذي يستمر 20 ثانية. اختر الكمبيوتر من القائمة وقارن **معرّف الكمبيوتر والرمز المكوّن من ستة أرقام** على الشاشتين. إذا تطابق الاثنان، فاضغط على **حسنًا** على الهاتف ثم **السماح** على Windows. إذا اختلف أيّ منهما، فاختر **رفض**. يمكنك أيضًا استخدام Studio على الهاتف لمسح رمز QR للاقتران من شاشة الكمبيوتر.
4. اضغط على **تشغيل الميكروفون** على الهاتف واسمح للتطبيق باستخدامه. للمكالمات، اختر **استخدامه كميكروفون USB** على Windows ثم اختر **Line (AirMic Studio)** كجهاز إدخال في تطبيق المكالمات. أبقِ مكبّرات الصوت المعتادة. اضغط على **إيقاف** على الهاتف لإنهاء استخدام الميكروفون.

اترك خيار **إدخال صوت أحادي** معطّلًا ليتحقّق Studio تلقائيًا من دعم كل ميكروفون لصوت ستيريو. إذا تطابقت القناتان، يصلهما الصوت الأحادي نفسه. عند إيقاف Opus، افتح **إعدادات الميكروفون** ثم **عمق البت للبث** واختر PCM16 أو PCM24 أو Float32 بتردّد 48 كيلوهرتز.

في Windows، يعمل تقليل الضوضاء باستخدام DeepFilterNet ومرشّح خفض الجهير عند 90 هرتز تلقائيًا. يقيس RTT زمن انتقال البيانات بين الهاتف والكمبيوتر ذهابًا وإيابًا. لا يُقاس فقد الحزم إلا عند استخدام Opus.

لبث WAV محليًا من دون تثبيت برنامج تشغيل، اختر **نسخ رابط البث المحلي** وافتح الرابط في OBS أو VLC على الكمبيوتر نفسه.

<a id="fr"></a>

## Français

**Essai privé uniquement. Ne diffusez pas cette version.** Le micro virtuel utilise [l’identifiant USB partagé 1209:0002](https://pid.codes/1209/0002/), réservé aux essais internes.

1. Ouvrez `AirMic-Studio.exe` sous Windows et installez `AirMic-Studio.apk` sur Android. Utilisez la version 0.4.2 sous Windows et la version 0.4.1 sur Android. Connectez les deux appareils au même réseau de confiance. Au démarrage, le son du micro ne sort pas des haut-parleurs du PC.
   - Pour télécharger l’APK, connectez les deux appareils au même réseau Wi-Fi de confiance et cliquez sur **Appli Android** sous Windows. Vous avez 5 minutes pour scanner le QR code de téléchargement avec l’appareil photo du téléphone. Après l’installation, cliquez sur **Retour à l’association** sur le PC.
   - Pour afficher l’un ou l’autre des QR codes en plein écran, cliquez sur l’icône à quatre coins ou sur le code lui-même, ou appuyez sur `F11`. Appuyez sur `Échap` (`Esc`) pour revenir.
2. **Micro Windows facultatif.** Si USBip manque sous Windows x64, arrêtez les transferts de fichiers. Les périphériques USB, y compris les disques externes, peuvent se déconnecter puis se reconnecter. Cliquez sur **Configurer le micro USB** et autorisez le téléchargement d’USBip 0.9.8.1. Accordez les droits d’administrateur au programme d’installation. Une fois l’installation terminée, redémarrez Windows manuellement et rouvrez Studio. Pour le flux WAV, passez cette étape.
3. **Associez le téléphone.** Tant qu’il n’est pas associé, laissez Studio au premier plan sur le téléphone. La recherche dure 20 secondes. Touchez votre PC et comparez **l’identifiant du PC et le code à six chiffres** sur les deux écrans. Si les deux correspondent, touchez **OK** sur le téléphone puis cliquez sur **Accepter** sous Windows. Sinon, cliquez sur **Refuser**. Vous pouvez aussi utiliser Studio sur le téléphone pour scanner le QR code d’association affiché sur le PC.
4. Touchez **Activer le micro** sur le téléphone et autorisez l’accès. Pour vos appels, cliquez sur **Utiliser comme micro USB** sous Windows et sélectionnez **Line (AirMic Studio)** comme entrée dans l’application d’appel. Gardez vos haut-parleurs habituels. Touchez **Arrêter** sur le téléphone pour libérer le micro.

Laissez **Entrée mono** désactivée pour que Studio vérifie si chaque micro capte en stéréo. Si les canaux sont identiques, ils reçoivent le même son mono. Une fois Opus désactivé, choisissez PCM16, PCM24 ou Float32 à 48 kHz dans **Réglages du micro** → **Profondeur de bits du flux**.

Sous Windows, la réduction du bruit avec DeepFilterNet et le filtre coupe-bas à 90 Hz sont activés par défaut. Le RTT mesure le temps d’aller-retour des données entre le téléphone et le PC. La perte de paquets est mesurée uniquement avec Opus.

Pour recevoir le flux WAV sans pilote, cliquez sur **Copier l’URL du flux local** et ouvrez le lien dans OBS ou VLC sur ce même PC.

<a id="bn"></a>

## বাংলা

**শুধু ব্যক্তিগত পরীক্ষার জন্য। এই সংস্করণটি কাউকে দেবেন না।** ভার্চুয়াল মাইকের [USB আইডি 1209:0002](https://pid.codes/1209/0002/) একাধিক প্রকল্পে ব্যবহৃত হয়। এটি শুধু অভ্যন্তরীণ পরীক্ষার জন্য সংরক্ষিত।

1. Windows-এ `AirMic-Studio.exe` খুলুন আর Android ফোনে `AirMic-Studio.apk` ইনস্টল করুন। Windows-এ 0.4.2 আর Android-এ 0.4.1 ব্যবহার করুন এবং একই বিশ্বস্ত নেটওয়ার্কে যুক্ত করুন। শুরুতে কম্পিউটারের স্পিকারে মাইকের শব্দ শোনা যাবে না।
   - APK ডাউনলোড করতে ফোন আর কম্পিউটার একই বিশ্বস্ত ওয়াই-ফাই নেটওয়ার্কে যুক্ত করে Windows-এ **Android অ্যাপ নিন** বেছে নিন। ৫ মিনিটের মধ্যে ফোনের নিজস্ব ক্যামেরা অ্যাপ দিয়ে ডাউনলোডের QR কোড স্ক্যান করুন। ইনস্টল করার পর কম্পিউটারে **সংযোগে ফিরুন** বেছে নিন।
   - যেকোনো একটি QR কোড পুরো স্ক্রিনে দেখতে চার কোণার আইকনে বা কোডটিতে ক্লিক করুন, অথবা `F11` চাপুন। ফিরতে `Esc` চাপুন।
2. **Windows-এ মাইক সেট আপ করা ঐচ্ছিক।** Windows x64-এ USBip না থাকলে আগে ফাইল ট্রান্সফার থামান। এক্সটার্নাল ড্রাইভসহ USB ডিভাইসগুলোর সংযোগ বিচ্ছিন্ন হয়ে আবার যুক্ত হতে পারে। **USB মাইক সেট আপ করুন** বেছে নিয়ে USBip 0.9.8.1 ডাউনলোডের অনুমতি দিন। ইনস্টলারকে অ্যাডমিনের অনুমতি দিন। কাজ শেষ হলে নিজে Windows রিস্টার্ট করে আবার Studio খুলুন। শুধু WAV ব্যবহার করলে এই ধাপটি বাদ দিন।
3. **ফোন যুক্ত করুন।** ফোনটি এখনও পেয়ার করা না থাকলে Studio স্ক্রিনে খোলা রাখুন। এটি ২০ সেকেন্ড ধরে কম্পিউটার খুঁজবে। তালিকায় আপনার কম্পিউটারে ট্যাপ করুন। দুই স্ক্রিনে **কম্পিউটারের আইডি আর ছয় অঙ্কের কোড** মিলিয়ে দেখুন। দুটোই মিললে তবেই ফোনে **ঠিক আছে** আর তারপর Windows-এ **অনুমতি দিন** বেছে নিন। না মিললে **প্রত্যাখ্যান করুন** বেছে নিন। চাইলে ফোনে Studio দিয়ে কম্পিউটারের পেয়ারিং QR কোডও স্ক্যান করতে পারেন।
4. ফোনে **মাইক চালু করুন** ট্যাপ করে মাইক ব্যবহারের অনুমতি দিন। কলের জন্য Windows-এ **USB মাইক চালু করুন** বেছে নিন। কলের অ্যাপে ইনপুট হিসেবে **Line (AirMic Studio)** নির্বাচন করুন। স্পিকার আগেরটাই রাখুন। মাইক ব্যবহার শেষ হলে ফোনে **বন্ধ করুন** ট্যাপ করুন।

**মোনো ইনপুট** বন্ধ রাখলে Studio প্রতিটি মাইকে স্টেরিও আছে কি না যাচাই করে। দুই চ্যানেলের শব্দ এক হলে দুটোতেই একই মোনো অডিও যায়। Opus বন্ধ করে **মাইকের সেটিংস** → **স্ট্রিমের বিট ডেপথ** থেকে PCM16, PCM24 বা Float32 বেছে নিন। স্যাম্পল রেট 48 kHz।

Windows-এ শুরু থেকেই শব্দ কমানোর জন্য DeepFilterNet আর 90 Hz লো কাট ফিল্টার চালু থাকে। ফোন আর কম্পিউটারের মধ্যে ডেটা যাতায়াতে কত সময় লাগে, তা RTT দেখায়। শুধু Opus ব্যবহার করলেই প্যাকেট লস মাপা হয়।

ড্রাইভার ছাড়া WAV পেতে **স্থানীয় স্ট্রিমের URL কপি করুন** বেছে নিয়ে একই কম্পিউটারে OBS বা VLC-তে লিংকটি খুলুন।

<a id="pt"></a>

## Português do Brasil

**Somente para testes privados. Não redistribua esta versão.** O microfone virtual usa o [identificador USB compartilhado 1209:0002](https://pid.codes/1209/0002/), reservado para testes internos.

1. Abra `AirMic-Studio.exe` no Windows e instale `AirMic-Studio.apk` no Android. Use a versão 0.4.2 no Windows e a 0.4.1 no Android. Conecte os dois aparelhos à mesma rede de confiança. Ao iniciar, o PC não reproduz o áudio do microfone.
   - Para baixar o APK, conecte o celular e o PC à mesma rede Wi-Fi de confiança e clique em **Baixar para Android** no Windows. Você tem 5 minutos para ler o QR code de download com a câmera do celular. Depois de instalar o app, clique em **Voltar ao pareamento** no PC.
   - Para ver qualquer um dos dois QR codes em tela cheia, clique no ícone de quatro cantos ou no próprio código, ou pressione `F11`. Para voltar, pressione `Esc`.
2. **Microfone do Windows opcional.** Se o USBip ainda não estiver instalado no Windows x64, interrompa as transferências de arquivos. Dispositivos USB, inclusive discos externos, podem se desconectar e voltar a se conectar. Clique em **Configurar microfone USB** e autorize o download do USBip 0.9.8.1. Dê permissão de administrador ao instalador. Depois da instalação, reinicie o Windows manualmente e abra o Studio de novo. Se for usar WAV, pule esta etapa.
3. **Pareie o celular.** Com o celular ainda sem pareamento, deixe o Studio aberto em primeiro plano. A busca dura 20 segundos. Toque no seu PC e confira **o ID do PC e o código de seis dígitos** nas duas telas. Só se os dois forem iguais, toque em **OK** no celular e depois em **Permitir** no Windows. Se houver diferença, clique em **Recusar**. Você também pode usar o Studio no celular para ler o QR code de pareamento na tela do PC.
4. No celular, toque em **Ativar microfone** e permita o acesso. Para chamadas, clique em **Usar como microfone USB** no Windows e selecione **Line (AirMic Studio)** como entrada no app de chamadas. Mantenha os alto-falantes de sempre. Toque em **Parar** no celular para liberar o microfone.

Deixe **Entrada mono** desativada para que o Studio verifique se cada microfone capta em estéreo. Se os canais forem idênticos, ambos recebem o mesmo áudio mono. Com o Opus desativado, escolha PCM16, PCM24 ou Float32 a 48 kHz em **Configurações do microfone** → **Profundidade de bits da transmissão**.

No Windows, a redução de ruído com DeepFilterNet e o corte de graves em 90 Hz vêm ativados por padrão. O RTT mede o tempo de ida e volta dos dados entre o celular e o PC. A perda de pacotes só é medida com o Opus.

Para receber WAV sem instalar o driver, clique em **Copiar URL do fluxo local** e abra o link no OBS ou VLC no mesmo PC.

<a id="ru"></a>

## Русский

**Только для закрытого тестирования. Не распространяйте эту сборку.** Виртуальный микрофон использует [общий тестовый идентификатор USB 1209:0002](https://pid.codes/1209/0002/). Он зарезервирован для внутренних испытаний.

1. В Windows запустите `AirMic-Studio.exe`, а на Android установите `AirMic-Studio.apk`. Для Windows нужна версия 0.4.2, для Android — 0.4.1. Подключите их к одной доверенной сети. По умолчанию звук с телефона на колонки не выводится.
   - Чтобы скачать APK, подключите оба устройства к одной доверенной сети Wi-Fi и нажмите **Скачать для Android** в Windows. В течение 5 минут отсканируйте QR-код для скачивания обычной камерой телефона. После установки нажмите **К подключению** на ПК.
   - Чтобы открыть любой из двух QR-кодов на весь экран, щёлкните по значку с четырьмя уголками или по самому коду либо нажмите `F11`. Для возврата нажмите `Esc`.
2. **Для звонков можно настроить микрофон в Windows.** Если на компьютере с Windows x64 нет USBip, сначала остановите передачу файлов. USB-устройства, в том числе внешние диски, могут переподключиться. Нажмите **Настроить USB-микрофон** и подтвердите загрузку USBip 0.9.8.1. Разрешите запуск установщика с правами администратора. После установки вручную перезагрузите Windows и снова откройте Studio. Для потока WAV этот шаг можно пропустить.
3. **Подключите телефон.** Если телефон ещё не связан с ПК, оставьте Studio открытым на экране телефона. Поиск идёт 20 секунд. Нажмите на свой ПК в списке. Сверьте **ID компьютера и шестизначный код** на обоих экранах. Только если совпадают оба, нажмите **ОК** на телефоне, а затем **Разрешить** в Windows. Если есть расхождения, нажмите **Отклонить**. Можно также открыть Studio на телефоне и отсканировать QR-код для подключения с экрана ПК.
4. На телефоне нажмите **Включить микрофон** и разрешите доступ к нему. Для звонков в Windows нажмите **Включить USB-микрофон**. В приложении для звонков выберите **Line (AirMic Studio)** в качестве микрофона. Оставьте привычные колонки или наушники. Чтобы освободить микрофон, нажмите **Остановить** на телефоне.

При выключенном режиме **Монозвук на входе** приложение автоматически определяет, записывает ли выбранный микрофон стереозвук. Если сигналы совпадают, в оба канала передаётся один и тот же монозвук. При выключенном Opus в разделе **Настройки микрофона** → **Разрядность потока** можно выбрать PCM16, PCM24 или Float32. Частота дискретизации — 48 кГц.

В Windows по умолчанию включены шумоподавление DeepFilterNet и срез низких частот на 90 Гц. RTT показывает, за сколько данные проходят путь между телефоном и ПК туда и обратно. Потери пакетов измеряются только при использовании Opus.

Чтобы получать WAV без драйвера, нажмите **Копировать адрес потока** и откройте ссылку в OBS или VLC на том же ПК.

<a id="ur"></a>

## اردو

**صرف نجی جانچ کے لیے۔ یہ ورژن کسی اور کو نہ دیں۔** ورچوئل مائیک کی [مشترکہ USB آئی ڈی 1209:0002](https://pid.codes/1209/0002/) صرف اندرونی جانچ کے لیے مختص ہے۔

1. Windows پر `AirMic-Studio.exe` کھولیں اور Android فون پر `AirMic-Studio.apk` انسٹال کریں۔ Windows پر ورژن 0.4.2 اور Android پر ورژن 0.4.1 استعمال کریں۔ دونوں ڈیوائسز کو ایک ہی قابلِ اعتماد نیٹ ورک سے جوڑیں۔ شروع میں مائیک کی آواز کمپیوٹر کے اسپیکر پر نہیں آتی۔
   - APK ڈاؤن لوڈ کرنے کے لیے دونوں ڈیوائسز کو ایک ہی قابلِ اعتماد وائی فائی نیٹ ورک سے جوڑیں اور Windows پر **اینڈرائیڈ ایپ لیں** پر کلک کریں۔ 5 منٹ کے اندر فون کی اپنی کیمرا ایپ سے ڈاؤن لوڈ کا QR کوڈ اسکین کریں۔ انسٹال کرنے کے بعد کمپیوٹر پر **واپس جائیں** پر کلک کریں۔
   - دونوں میں سے کسی بھی QR کوڈ کو پوری اسکرین پر دیکھنے کے لیے چار کونوں والے آئیکن یا خود کوڈ پر کلک کریں یا `F11` دبائیں۔ واپس آنے کے لیے `Esc` دبائیں۔
2. **Windows میں مائیک سیٹ اپ کرنا اختیاری ہے۔** اگر Windows x64 پر USBip انسٹال نہیں تو پہلے فائلوں کی منتقلی روک دیں۔ بیرونی ڈرائیوز سمیت USB ڈیوائسز کا کنکشن کچھ دیر کے لیے منقطع ہو کر بحال ہو سکتا ہے۔ **USB مائیک سیٹ اپ کریں** منتخب کریں اور USBip 0.9.8.1 ڈاؤن لوڈ کرنے کی اجازت دیں۔ انسٹالر کو ایڈمن کی اجازت دیں۔ انسٹالیشن کے بعد خود Windows ری اسٹارٹ کریں اور Studio دوبارہ کھولیں۔ صرف WAV کے لیے یہ مرحلہ چھوڑ دیں۔
3. **فون جوڑیں۔** اگر فون پہلے سے منسلک نہیں تو Studio کو فون کی اسکرین پر کھلا رکھیں۔ ایپ 20 سیکنڈ تک کمپیوٹر تلاش کرے گی۔ فہرست میں اپنے کمپیوٹر پر ٹیپ کریں۔ دونوں اسکرینوں پر **کمپیوٹر کی آئی ڈی اور چھ ہندسوں کا کوڈ** ملائیں۔ دونوں یکساں ہوں تب ہی فون پر **ٹھیک ہے** اور پھر Windows پر **اجازت دیں** منتخب کریں۔ اگر کوئی فرق ہو تو **انکار کریں** منتخب کریں۔ آپ فون پر Studio سے کمپیوٹر کی اسکرین پر موجود پیئرنگ کا QR کوڈ بھی اسکین کر سکتے ہیں۔
4. فون پر **مائیک آن کریں** پر ٹیپ کریں اور مائیک استعمال کرنے کی اجازت دیں۔ کال کے لیے Windows پر **بطور USB مائیک استعمال کریں** منتخب کریں اور کال کی ایپ میں ان پٹ کے لیے **Line (AirMic Studio)** چنیں۔ اسپیکر وہی رہنے دیں۔ مائیک کا استعمال روکنے کے لیے فون پر **بند کریں** پر ٹیپ کریں۔

**مونو ان پٹ** بند رکھیں تاکہ Studio خود ہر مائیک پر سٹیریو کی جانچ کرے۔ دونوں چینلوں کی آواز ایک جیسی ہو تو دونوں پر وہی مونو آڈیو جاتی ہے۔ Opus بند کر کے **مائیک کی سیٹنگز** میں **اسٹریم کی بِٹ ڈیپتھ** کھولیں اور PCM16، PCM24 یا Float32 چنیں۔ سیمپل ریٹ 48 kHz ہے۔

Windows پر شور کم کرنے کے لیے DeepFilterNet اور 90 ہرٹز کا لو کٹ فلٹر پہلے سے آن ہیں۔ RTT بتاتا ہے کہ فون اور کمپیوٹر کے درمیان ڈیٹا کو آنے جانے میں کتنا وقت لگتا ہے۔ صرف Opus استعمال کرتے وقت ضائع ہونے والے پیکٹوں کی شرح ناپی جاتی ہے۔

ڈرائیور کے بغیر WAV کے لیے **مقامی اسٹریم کا لنک کاپی کریں** منتخب کریں۔ اسی کمپیوٹر پر OBS یا VLC میں لنک کھولیں۔

<a id="id"></a>

## Bahasa Indonesia

**Khusus untuk pengujian pribadi. Jangan sebarkan versi ini.** Mikrofon virtual menggunakan [ID USB bersama 1209:0002](https://pid.codes/1209/0002/) yang dikhususkan untuk pengujian internal.

1. Buka `AirMic-Studio.exe` di Windows dan instal `AirMic-Studio.apk` di Android. Gunakan versi 0.4.2 di Windows dan 0.4.1 di Android. Hubungkan keduanya ke jaringan tepercaya yang sama. Saat aplikasi dibuka, suara mikrofon belum diputar melalui speaker PC.
   - Untuk mengunduh APK, hubungkan ponsel dan PC ke jaringan Wi-Fi tepercaya yang sama, lalu klik **Unduh aplikasi Android** di Windows. Dalam 5 menit, pindai kode QR unduhan dengan kamera bawaan ponsel. Setelah aplikasi terinstal, klik **Kembali ke koneksi** di PC.
   - Untuk melihat salah satu kode QR dalam mode layar penuh, klik ikon empat sudut atau kode QR itu sendiri, atau tekan `F11`. Tekan `Esc` untuk kembali.
2. **Mikrofon Windows bersifat opsional.** Jika USBip belum terpasang di Windows x64, hentikan transfer berkas terlebih dahulu. Perangkat USB, termasuk drive eksternal, bisa terputus lalu tersambung kembali. Klik **Siapkan mikrofon USB** dan setujui unduhan USBip 0.9.8.1. Izinkan penginstal berjalan sebagai administrator. Setelah selesai, mulai ulang Windows secara manual dan buka kembali Studio. Lewati langkah ini untuk WAV.
3. **Sandingkan ponsel.** Jika ponsel belum disandingkan, biarkan Studio terbuka di layar ponsel. Pencarian berlangsung selama 20 detik. Ketuk PC Anda, lalu cocokkan **ID PC dan kode enam digit** di kedua layar. Hanya jika keduanya cocok, ketuk **Oke** di ponsel lalu klik **Izinkan** di Windows. Jika ada perbedaan, klik **Tolak**. Anda juga bisa menggunakan Studio di ponsel untuk memindai kode QR penyandingan di layar PC.
4. Ketuk **Aktifkan mikrofon** di ponsel dan izinkan akses mikrofon. Untuk panggilan, klik **Jadikan mikrofon USB** di Windows, lalu pilih **Line (AirMic Studio)** sebagai input di aplikasi panggilan. Tetap gunakan speaker biasa. Ketuk **Hentikan** di ponsel untuk mengakhiri penggunaan mikrofon.

Biarkan **Input mono** nonaktif agar Studio memeriksa dukungan stereo setiap mikrofon secara otomatis. Jika kedua kanal sama, keduanya menerima audio mono yang sama. Saat Opus nonaktif, pilih PCM16, PCM24, atau Float32 pada 48 kHz di **Setelan mikrofon** → **Kedalaman bit audio yang dikirim**.

Di Windows, peredam bising DeepFilterNet dan filter pemotong frekuensi rendah 90 Hz sudah aktif sejak awal. RTT mengukur waktu tempuh data dari ponsel ke PC dan kembali lagi. Studio hanya mengukur persentase paket yang hilang saat menggunakan Opus.

Untuk menerima WAV tanpa driver, klik **Salin URL siaran lokal**, lalu buka tautannya di OBS atau VLC pada PC yang sama.
