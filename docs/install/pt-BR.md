# Use o celular como microfone no Windows

A opção de microfone USB está em teste privado com o AirMic 1.4-dev para Windows e o AirMic 1.2 para Android. A versão pública 1.3 para Windows ainda não tem essa opção. O microfone USB é um dispositivo virtual no PC. O celular continua enviando o áudio por Wi-Fi.

Você precisa do Windows 11 x64 e do Android 8 ou mais recente. No PC, escolha o idioma na parte de cima da janela do AirMic. No celular, o app segue o idioma do sistema. A partir do Android 13, você pode alterá-lo em Configurações → Apps → AirMic → Idioma.

O AirMic acompanha o tema claro ou escuro de cada aparelho. Você pode usar o tema escuro no celular e o claro no PC.

O arquivo EXE para Windows já vem com o Python e as bibliotecas necessárias. Você não precisa instalar o Python nem digitar comandos.

## Prepare o Windows para as chamadas

Pule esta etapa se você só usa a transmissão local no OBS ou se já instalou o cliente USB/IP. Antes de instalar, crie um ponto de restauração no Windows e espere terminar a cópia de arquivos entre o PC e suas unidades USB. O instalador reinicia os hubs raiz USB 3.0, o que pode desconectar os dispositivos por alguns instantes.

Baixe separadamente o instalador x64 com assinatura digital na página do [usbip-win2 0.9.8.1](https://github.com/vadimgrn/usbip-win2/releases/tag/v.0.9.8.1). Execute-o como administrador e selecione `Main Files` e `Client`. Reinicie o PC se o Windows solicitar.

## Conecte o celular ao PC

1. Conecte os dois aparelhos à mesma rede doméstica de confiança. Abra o `AirMic.exe` no PC. Esta versão não tem assinatura digital. No firewall, permita o acesso apenas em redes privadas.
2. Copie o `AirMic.apk` para o celular via USB e abra o arquivo. Se precisar autorizar o gerenciador de arquivos a instalar apps, retire essa permissão depois. Outra opção é clicar em **Baixar para Android** e ler o código com a câmera do celular. O download temporário usa HTTP sem criptografia. Depois, clique em **Voltar ao pareamento**.
3. No AirMic do celular, toque em **Ler QR de pareamento**. Permita o acesso à câmera, leia o código de pareamento e confira o endereço do PC. Não compartilhe esse código.
4. Toque em **Ativar microfone** e permita o acesso. Fale e confira se os dois medidores se mexem. Ative as notificações para ter acesso aos botões **Silenciar** e **Parar**. A segunda opção libera o microfone.

## Teste o áudio da chamada

Sempre que abrir o AirMic no PC, escolha **Microfone USB AirMic** em **Saída de áudio**. No app de chamadas, selecione `Line (AirMic)` como microfone. O Windows pode incluir um número no nome, como em `Line (2- AirMic)`. Para ouvir, mantenha os fones de ouvido ou alto-falantes de costume.

Fale e acompanhe o medidor do microfone no app de chamadas. Silencie o microfone no celular, veja se o nível cai e ative o microfone de novo. Se ele não aparecer na lista, clique em **Atualizar** no AirMic e abra novamente a lista de microfones no app de chamadas.

No OBS, dispense o driver extra. Clique em **Copiar URL do fluxo local** e cole o endereço em uma fonte de mídia com a opção “Arquivo local” desmarcada.

## Ajuste o microfone

Se o celular estiver na mesa, experimente **Mãos livres** em **Configurações do microfone**. Para usar o microfone do fone, conecte-o ao celular, habilite as chamadas por Bluetooth e selecione o fone em **Entrada**. Se a conexão falhar, reabra o AirMic no PC e leia o novo código.

O OpenAI Codex gerou o código e as traduções do AirMic sob orientação humana. As traduções ainda não passaram por uma revisão independente de falantes nativos.
