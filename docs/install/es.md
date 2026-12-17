# Usa el móvil como micrófono en Windows

La opción de micrófono USB está en pruebas privadas con AirMic 1.4-dev para Windows y AirMic 1.2 para Android. La versión pública 1.3 para Windows no la incluye. El dispositivo USB es virtual y se crea en el PC. El móvil sigue enviando el audio por Wi-Fi.

Necesitas Windows 11 x64 y Android 8 o posterior. En el PC, elige el idioma en la parte superior de AirMic. En el móvil se usa el idioma del sistema. A partir de Android 13 puedes cambiarlo en Ajustes → Aplicaciones → AirMic → Idioma.

AirMic se adapta al modo claro u oscuro de cada dispositivo. Puedes tener el móvil en modo oscuro y el PC en modo claro.

El archivo EXE para Windows incluye Python y las bibliotecas necesarias. No hace falta instalar Python ni ejecutar comandos.

## Prepara Windows para las llamadas

Omite este paso si solo vas a usar la transmisión local en OBS o si ya tienes instalado el cliente USB/IP. Antes de empezar, crea un punto de restauración en Windows y espera a que terminen las transferencias de archivos con unidades USB. El instalador reinicia los concentradores raíz USB 3.0 y los dispositivos conectados pueden desconectarse unos segundos.

Descarga por separado el instalador x64 con firma digital de [usbip-win2 0.9.8.1](https://github.com/vadimgrn/usbip-win2/releases/tag/v.0.9.8.1). Ejecútalo como administrador y selecciona `Main Files` y `Client`. Reinicia el PC si Windows te lo pide.

## Conecta el móvil al PC

1. Conecta ambos equipos a la misma red privada de confianza. Abre `AirMic.exe` en el PC. Esta versión no tiene firma digital. En el cortafuegos, permite el acceso solo en redes privadas.
2. Copia `AirMic.apk` al móvil por USB y ábrelo. Si das permiso al gestor de archivos para instalar aplicaciones, retíraselo al terminar. También puedes pulsar **Descargar para Android** en el PC y escanear el código con la cámara del móvil. La descarga temporal usa HTTP sin cifrar. Después, pulsa **Volver al QR**.
3. En AirMic para Android, toca **Escanear QR de vinculación**, permite el acceso a la cámara y escanea el código de vinculación. Comprueba la dirección del PC. No compartas este código.
4. Toca **Activar micrófono** y concede el permiso. Habla y comprueba que se muevan ambos indicadores. Activa las notificaciones para acceder a **Silenciar** y **Detener**. Esta última opción libera el micrófono.

## Haz una prueba de llamada

Cada vez que abras AirMic en el PC, elige **Micrófono USB AirMic** en **Salida de audio**. En la aplicación de llamadas, selecciona `Line (AirMic)` como micrófono. Windows puede añadir un número al nombre, por ejemplo, `Line (2- AirMic)`. Para escuchar, mantén tus auriculares o altavoces habituales.

Habla y observa el indicador del micrófono en la aplicación de llamadas. Silencia el micrófono en AirMic desde el móvil, comprueba que baje el nivel y vuelve a activarlo. Si no aparece en la lista, pulsa **Actualizar** en AirMic y vuelve a abrir la lista en la aplicación de llamadas.

En OBS no hace falta otro controlador. Pulsa **Copiar URL del flujo local** y pega el enlace en una fuente multimedia con «Archivo local» desmarcado.

## Ajusta la captación

Si dejas el móvil sobre la mesa, prueba **Manos libres** en **Ajustes del micrófono**. Para usar auriculares, conéctalos al móvil, habilita las llamadas por Bluetooth y selecciónalos en **Entrada**. Si falla la conexión, reinicia AirMic en el PC y escanea el nuevo código.

OpenAI Codex generó el código y las traducciones de AirMic bajo supervisión humana. Las traducciones aún no cuentan con una revisión independiente de hablantes nativos.
