# Conectar seu canal ao YouTube

Este guia usa o seu canal, o seu projeto no Google Cloud e a sua conta do Windows. Depois de preparar o ambiente conforme o [guia do projeto](../README.md), execute os comandos no PowerShell, na raiz do projeto.

## 1. Preparar o canal e o Google Cloud

1. Entre no YouTube com a conta proprietária do canal. Crie o canal se necessário e copie o **ID do canal**, que começa com `UC`. Se você só foi convidado pelas permissões do YouTube Studio, peça ao proprietário para fazer a conexão. O YouTube informa que esse tipo de acesso delegado não abrange as APIs. [Criar um canal](https://support.google.com/youtube/answer/1646861?hl=pt-BR) · [Encontrar o ID](https://support.google.com/youtube/answer/3250431?hl=pt-BR) · [Permissões do canal](https://support.google.com/youtube/answer/9481328?hl=pt-BR)
2. Crie um projeto no Google Cloud e ative a **YouTube Data API v3** na Biblioteca de APIs do mesmo projeto. No menu **Google Auth Platform**, preencha o nome do aplicativo e os e-mails de contato. [Guia oficial de envio pela API](https://developers.google.com/youtube/data/guides/uploading_a_video) · [YouTube Data API v3 no Cloud](https://console.cloud.google.com/apis/library/youtube.googleapis.com)
3. Em **Público-alvo**, configure o modo adequado ao seu caso. Se usar **Externo** em **Teste**, adicione a conta do Google que fará a autorização à lista de usuários de teste. Em modo **Pessoal**, apenas a conta que criou o app pode autorizá-lo. Confirme o destino com o comando `check` antes de ativar a fila, especialmente se você administra mais de um canal. [Público-alvo e modos do Google](https://support.google.com/cloud/answer/15549945)
4. Em **Acesso a dados**, inclua as permissões abaixo. Em **Clientes**, crie um ID OAuth do tipo **App para computador**, baixe o JSON e mantenha-o em uma pasta privada, fora do projeto. [Configuração do OAuth para desktop](https://developers.google.com/identity/protocols/oauth2/native-app) · [Permissão de envio](https://developers.google.com/youtube/data/reference/rest/v3/videos/insert#authorization)

| Permissão | Uso pelo projeto |
| --- | --- |
| `https://www.googleapis.com/auth/youtube.upload` | Enviar os arquivos e as configurações aprovadas para publicação. |
| `https://www.googleapis.com/auth/youtube.readonly` | Confirmar o canal, conferir os envios e ler as contagens do painel. |

O app cria um endereço temporário `http://127.0.0.1:<porta>/` e usa PKCE. Conclua o consentimento no navegador **no mesmo computador** em que executou o comando. O cliente de desktop aceita o retorno pela interface de loopback, sem cadastrar manualmente essa porta ou disponibilizar o programa na internet. [Redirecionamento para o app de desktop](https://developers.google.com/identity/protocols/oauth2/native-app)

## 2. Autorizar e conferir o destino

Substitua os exemplos pelo caminho do seu JSON e pelo seu ID de canal. Revise a tela de consentimento do Google e escolha o canal correto. O comando `check` confirma a conta conectada sem enviar vídeo.

```powershell
$canal = 'UC_ID_DO_SEU_CANAL'
$cliente = 'C:\pasta-privada\cliente-oauth-desktop.json'
.\.venv\Scripts\python.exe -X utf8 youtube_upload.py authorize --client-secrets $cliente --channel-id $canal
.\.venv\Scripts\python.exe -X utf8 youtube_upload.py check --channel-id $canal
```

O modo **Externo em Teste** serve para os primeiros envios. Para estas permissões do YouTube, a autorização de teste expira em sete dias. Para operar em produção, use **Google Auth Platform → Público-alvo → Publicar app** e acompanhe a revisão que o Google solicitar. A tela de marca e as permissões têm verificações próprias. Execute `authorize` novamente com o cliente correto depois de concluir a configuração e confirme o canal com `check`. [Modo de teste e produção](https://support.google.com/cloud/answer/15549945) · [Verificação de marca](https://support.google.com/cloud/answer/15549049?hl=pt-BR)

Para a marca de um aplicativo externo em produção, prepare uma página inicial pública que explique o app e encaminhe à política de privacidade. A política deve explicar quais dados do YouTube o app consulta, como usa e protege os dados, e como o usuário pode revogar o acesso ou pedir a remoção dos dados locais. Em **Branding**, use os endereços exatos, cadastre o domínio em **Domínios autorizados** e confirme a propriedade no Search Console com uma conta que seja proprietária ou editora do projeto. O recurso de verificação segue o tipo de propriedade cadastrado no Search Console. [Requisitos de marca e propriedade](https://support.google.com/cloud/answer/13464321?hl=pt-BR) · [Verificar um site](https://support.google.com/webmasters/answer/9008080?hl=pt-BR) · [Políticas da API](https://developers.google.com/youtube/terms/developer-policies)

## 3. Aprovar o primeiro lote e instalar o agendador

1. Gere uma agenda com o comando abaixo. Revise cada título, descrição, fonte e data. Preencha `channel_id` no JSON e ajuste `made_for_kids` conforme o público real. Respeite os direitos autorais, as Diretrizes da Comunidade e as regras de divulgação de conteúdo alterado ou sintético aplicáveis aos vídeos. [Configuração de público](https://support.google.com/youtube/answer/9528076?hl=pt-BR) · [Diretrizes da Comunidade](https://www.youtube.com/howyoutubeworks/policies/community-guidelines/) · [Conteúdo alterado ou sintético](https://support.google.com/youtube/answer/14328491?hl=pt-BR)
2. Escolha `visibility` na agenda. `private` permite conferir o arquivo no Studio antes de decidir quando publicar. Em uma agenda `public`, a automação envia o vídeo como privado, com `publishAt` igual à data aprovada. O YouTube libera o vídeo no horário agendado após o envio e o processamento. O programa usa horários de publicação UTC−03:00. [Agendar a publicação](https://support.google.com/youtube/answer/1270709?hl=pt-BR) · [Campos de envio pela API](https://developers.google.com/youtube/data/reference/rest/v3/videos/insert)
3. Gere os arquivos com `stage` e confira os vídeos. Rode `approve`, leia a lista exibida e digite a frase pedida no terminal só se concordar com aquele conteúdo, visibilidade e horários. Mudanças na agenda exigem nova aprovação. [Controle do usuário em operações de publicação](https://developers.google.com/youtube/terms/developer-policies)

```powershell
.\.venv\Scripts\python.exe -X utf8 channel.py plan --weeks 1 --channel-id $canal --output outputs/primeiro-lote.json
# Edite e confira a agenda antes de executar os próximos comandos.
.\.venv\Scripts\python.exe -X utf8 channel.py stage outputs/primeiro-lote.json
.\.venv\Scripts\python.exe -X utf8 calendar_report.py outputs/primeiro-lote.json --output outputs/primeiro-lote.html
.\.venv\Scripts\python.exe -X utf8 channel.py approve outputs/primeiro-lote.json
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scheduler.ps1
.\.venv\Scripts\python.exe -X utf8 channel.py status
```

A tarefa do Windows roda sob a conta que a instalou, quando essa conta entra no computador e nas janelas diárias configuradas em `scheduler.ps1`. Mantenha a sessão aberta e o computador conectado para os próximos envios. A execução deixa o resultado em `%LOCALAPPDATA%\QuizGeografia\scheduler.log` e atualiza `outputs/painel-canal.html` quando consegue ler o YouTube. O aplicativo abre a janela normal de envio 36 horas antes e encerra a janela 45 minutos antes da publicação. A opção `upload_ahead` permite antecipar os envios de uma agenda pública e mantém o horário de publicação aprovado.

## 4. Resolver problemas sem duplicar vídeos

| O que você vê | O que fazer |
| --- | --- |
| `access_denied` em teste | Confira se a conta que abriu o consentimento está na lista de testadores do projeto correto. |
| `client_user_mismatch` | O cliente foi criado em modo Pessoal por outra conta. Autorize com a conta que o criou ou configure seu próprio projeto com o tipo adequado. |
| `redirect_uri_mismatch` ou o terminal expira antes de concluir | Confirme se o JSON veio de um cliente OAuth **App para computador** e conclua no navegador do mesmo computador. Execute `authorize` de novo para abrir outra sessão temporária. |
| O programa detecta outro canal | Selecione a conta proprietária e o canal esperado no consentimento. Compare o ID com `channel_id` na agenda. |
| Autorização expirada ou revogada | Repita `authorize` e `check` para o mesmo canal. Isso preserva a agenda e os registros de envio. |
| `uploadLimitExceeded` | O canal atingiu seu limite de envios. O programa adia novas tentativas por 24 horas. A cota do projeto na API é um limite separado. [Limite de envios](https://support.google.com/youtube/answer/57407?hl=pt-BR) · [Cotas da API](https://developers.google.com/youtube/data/reference/rest/v3/videos/insert) |
| Resultado incerto ou processamento incompleto | Confira o episódio em **Conteúdo** no YouTube Studio e consulte `scheduler.log`. Preserve `result.json` e `upload.json` de cada episódio. O programa usa esses arquivos para retomar envios e evitar duplicatas. |
| A janela de envio terminou | Confira o Studio. Se o episódio ainda não foi enviado, escolha um horário futuro e aprove a agenda corrigida. Se já estiver no Studio, gerencie a publicação por lá. |

Para interromper novos envios, use `channel.py pause`. A tarefa volta a usar a fila após uma nova aprovação. Para desconectar o app, use `youtube_upload.py revoke` ou remova o acesso nas permissões da Conta Google. A pausa e a revogação afetam os próximos envios. Para mudar o que o YouTube já recebeu, use o Studio. [Gerenciar permissões](https://myaccount.google.com/permissions) · [YouTube Studio](https://studio.youtube.com/)

## 5. Acompanhar monetização

O painel local mostra o andamento da agenda e as contagens brutas do canal. Em **Monetização** no YouTube Studio, acompanhe as horas públicas qualificadas de vídeos longos e as visualizações qualificadas de Shorts. A participação no Programa de Parcerias depende da revisão do canal, além dos requisitos de público e da configuração do AdSense. O YouTube analisa a originalidade e o valor do conteúdo e pode recusar canais com vídeos genéricos produzidos em massa. O responsável pelo canal faz a inscrição e aceita os termos de monetização no Studio. [YouTube Studio](https://studio.youtube.com/) · [Requisitos do Programa de Parcerias](https://support.google.com/youtube/answer/72851?hl=pt-BR) · [Políticas de monetização](https://support.google.com/youtube/answer/1311392?hl=pt-BR)

Para participar da receita de anúncios, é preciso ter 1.000 inscritos e atingir uma de duas marcas. A primeira é de 4.000 horas públicas qualificadas nos últimos 12 meses. A segunda é de 10 milhões de visualizações qualificadas de Shorts nos últimos 90 dias. Nas regiões com o programa expandido, alguns recursos de financiamento por fãs e do Shopping têm requisitos iniciais próprios. A aba **Monetização** mostra os recursos disponíveis para o seu canal. [Requisitos dos recursos de monetização](https://support.google.com/youtube/answer/94522?hl=pt-BR)
