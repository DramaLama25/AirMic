# Usa el móvil como micrófono en Windows

Necesitas Windows 11 x64 y Android 8 o posterior. En el PC, elige el idioma en la parte superior de AirMic. En el móvil se usa el idioma del sistema. A partir de Android 13 puedes cambiarlo en Ajustes → Aplicaciones → AirMic → Idioma.

AirMic se adapta al modo claro u oscuro de cada dispositivo. Puedes tener el móvil en modo oscuro y el PC en modo claro.

El archivo EXE para Windows incluye Python y las bibliotecas necesarias. No hace falta instalar Python ni ejecutar comandos.

## Conecta el móvil al PC

1. Conecta ambos equipos a la misma red privada de confianza. Abre `AirMic.exe` en el PC. Esta versión no tiene firma digital. En el cortafuegos, permite el acceso solo en redes privadas.
2. Copia `AirMic.apk` al móvil por USB y ábrelo. Si das permiso al gestor de archivos para instalar aplicaciones, retíraselo al terminar. También puedes pulsar **Descargar para Android** en el PC y escanear el código con la cámara del móvil. La descarga temporal usa HTTP sin cifrar. Después, pulsa **Volver al QR**.
3. En AirMic para Android, toca **Escanear QR de vinculación**, permite el acceso a la cámara y escanea el código de vinculación. Comprueba la dirección del PC. No compartas este código.
4. Toca **Activar micrófono** y concede el permiso. Habla y comprueba que se muevan ambos indicadores. Activa las notificaciones para acceder a **Silenciar** y **Detener**. Esta última opción libera el micrófono.

## Haz una prueba de llamada

Si ya tienes un cable de audio virtual, úsalo. Si te hace falta uno, **Configurar micrófono** ofrece [VAC Lite](https://vac.muzychenko.net/en/download.htm), un controlador propietario gratuito solo para uso doméstico privado sin fines de lucro. Tras instalarlo, revisa qué altavoces usa Windows.

Elige **Line 1 (Virtual Audio Cable)** en **Salida de audio** de AirMic y como **micrófono** en la aplicación de llamadas. Escucha por los altavoces o los auriculares. Si los indicadores se mueven pero la prueba no se oye, cierra las demás aplicaciones que usen el cable y pulsa **Actualizar**.

En OBS no hace falta otro controlador. Pulsa **Copiar URL del flujo local** y pega el enlace en una fuente multimedia con «Archivo local» desmarcado.

## Ajusta la captación

Si dejas el móvil sobre la mesa, prueba **Manos libres** en **Ajustes del micrófono**. Para usar auriculares, conéctalos al móvil, habilita las llamadas por Bluetooth y selecciónalos en **Entrada**. Si falla la conexión, reinicia AirMic en el PC y escanea el nuevo código.

OpenAI Codex generó el código y las traducciones de AirMic bajo supervisión humana. Las traducciones aún no cuentan con una revisión independiente de hablantes nativos.
