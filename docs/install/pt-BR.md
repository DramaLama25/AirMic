# Use o celular como microfone no Windows

Você precisa do Windows 11 x64 e do Android 8 ou mais recente. No PC, escolha o idioma na parte de cima da janela do AirMic. No celular, o app segue o idioma do sistema. A partir do Android 13, você pode alterá-lo em Configurações → Apps → AirMic → Idioma.

O AirMic acompanha o tema claro ou escuro de cada aparelho. Você pode usar o tema escuro no celular e o claro no PC.

O arquivo EXE para Windows já vem com o Python e as bibliotecas necessárias. Você não precisa instalar o Python nem digitar comandos.

## Conecte o celular ao PC

1. Conecte os dois aparelhos à mesma rede doméstica de confiança. Abra o `AirMic.exe` no PC. Esta versão não tem assinatura digital. No firewall, permita o acesso apenas em redes privadas.
2. Copie o `AirMic.apk` para o celular via USB e abra o arquivo. Se precisar autorizar o gerenciador de arquivos a instalar apps, retire essa permissão depois. Outra opção é clicar em **Baixar para Android** e ler o código com a câmera do celular. O download temporário usa HTTP sem criptografia. Depois, clique em **Voltar ao pareamento**.
3. No AirMic do celular, toque em **Ler QR de pareamento**. Permita o acesso à câmera, leia o código de pareamento e confira o endereço do PC. Não compartilhe esse código.
4. Toque em **Ativar microfone** e permita o acesso. Fale e confira se os dois medidores se mexem. Ative as notificações para ter acesso aos botões **Silenciar** e **Parar**. A segunda opção libera o microfone.

## Teste o áudio da chamada

Se já usa um cabo de áudio virtual, pode mantê-lo. Caso contrário, **Configurar microfone** oferece o [VAC Lite](https://vac.muzychenko.net/en/download.htm), um driver proprietário gratuito apenas para uso doméstico particular sem geração de renda. Após a instalação, confira a saída de som padrão do Windows.

Selecione **Line 1 (Virtual Audio Cable)** em **Saída de áudio** no AirMic e como **microfone** no app de chamadas. Para ouvir, use fones ou caixas de som. Se os medidores se mexerem mas o teste ficar sem som, feche outros apps que usam o cabo e clique em **Atualizar**.

No OBS, dispense o driver extra. Clique em **Copiar URL do fluxo local** e cole o endereço em uma fonte de mídia com a opção “Arquivo local” desmarcada.

## Ajuste o microfone

Se o celular estiver na mesa, experimente **Mãos livres** em **Configurações do microfone**. Para usar o microfone do fone, conecte-o ao celular, habilite as chamadas por Bluetooth e selecione o fone em **Entrada**. Se a conexão falhar, reabra o AirMic no PC e leia o novo código.

O OpenAI Codex gerou o código e as traduções do AirMic sob orientação humana. As traduções ainda não passaram por uma revisão independente de falantes nativos.
