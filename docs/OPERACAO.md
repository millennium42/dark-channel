# Operação

## Produção e revisão

1. Escolha as pautas no [catálogo](../data/README.md) e revise as fontes. Para um formato explicativo, crie um roteiro de aula em `data/aulas/`.
2. Gere a agenda com `channel.py plan`. Use uma data inicial futura. O gerador trabalha com segundas-feiras e exibe horários de Brasília.
3. Rode `channel.py stage AGENDA.json` para preparar a mídia e `calendar_report.py AGENDA.json` para revisar descrições e assistir aos vídeos. A produção em lote tem até três processos. Uma nova execução confere e reaproveita o que estiver pronto.
4. Teste um lote curto e privado no seu canal antes de aprovar um calendário público. Após testar o envio, ajuste a próxima agenda em um arquivo próprio.

Para criar outro lote a partir do catálogo, use `--short-from` e `--long-from`. Para ampliar uma agenda válida preservando os episódios existentes, use `channel.py extend AGENDA.json --weeks 53 --output NOVA_AGENDA.json`. `extend` ativa narração nos episódios que ainda não iniciaram o upload e requer o modelo de voz instalado.

## Executar no Windows

Depois de conectar o canal e aprovar a agenda, registre a tarefa na conta que tem o ambiente virtual e os arquivos de execução.

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scheduler.ps1
Get-ScheduledTask -TaskName 'Mapa-em-Pistas-YouTube'
Get-ScheduledTaskInfo -TaskName 'Mapa-em-Pistas-YouTube'
~~~

A tarefa roda após login e às 10h15, 16h15 e 22h45, no horário local do Windows. Para usar esses horários em Brasília, confira o fuso do computador. Ela precisa de uma sessão interativa e não abre um servidor. Ao registrar uma segunda instalação, escolha outro nome de tarefa no script para apurar as duas separadamente. Para uma execução pontual, use `channel.py run`.

O comando `channel.py status` mostra o lote ativo. `channel.py pause` interrompe novos envios. Para retomar, revise e autorize o lote novamente. Vídeos que o YouTube já recebeu ficam sob controle do proprietário no Studio.

## Onde ficam os arquivos

`DARK_CHANNEL_STATE_DIR` pode apontar para qualquer diretório local absoluto. O padrão no Windows é `%LOCALAPPDATA%\QuizGeografia`. Em sistemas Unix é `$XDG_DATA_HOME/QuizGeografia` ou `~/.local/share/QuizGeografia`.

| Local | Conteúdo |
| --- | --- |
| `Voice/` | Modelo de voz, configuração e ficha com hashes conferidos |
| `YouTube/authorization.json` | Autorização da conta, guardada no perfil local |
| `approved.json` e `paused` | Versão aprovada e controle de pausa |
| `episodes/<id>/upload.json` | Diário da sessão retomável, tratado como segredo |
| `episodes/<id>/result.json` | Recibo do vídeo enviado e retorno da conferência |
| `scheduler.log` | Saída da tarefa do Windows |
| `outputs/` no checkout | Pilotos, agendas, calendário, painel e exportações |

Use a mesma pasta de estado para voz, preparo, OAuth, painel e envio. Se precisar de uma pasta diferente na tarefa do Windows, configure `DARK_CHANNEL_STATE_DIR` como variável persistente da conta antes de registrar a tarefa. Uma variável definida só na janela atual vale para comandos executados nela.

## Recuperar

| Sintoma | Ação |
| --- | --- |
| FFmpeg ausente | Confira `ffmpeg -version` e `ffprobe -version` no mesmo ambiente que executa o Python. No Windows, abra outro terminal depois de ajustar o PATH. |
| Modelo de voz ausente ou inválido | Rode `narration.py` para baixar e conferir os arquivos. |
| Já há execução ativa | Aguarde a outra tarefa. O sistema libera o bloqueio ao encerrar o processo. |
| Google devolve `invalid_grant` | Reconecte o mesmo canal com `youtube_upload.py authorize`. Confira o público-alvo do aplicativo se o token expirar a cada sete dias. |
| YouTube devolve `uploadLimitExceeded` | Aguarde o limite registrado. Uma tentativa elegível ocorre quando a tarefa rodar novamente com o computador disponível. |
| Upload inconclusivo | Confira o Studio e preserve o diário. A operação já pode ter sido recebida. |
| Horário encerrado | Confira se o vídeo existe no Studio. Para um episódio realmente pendente, ajuste a data em um lote revisado. Um envio já iniciado pode estar vinculado aos metadados anteriores. |
| Painel sem dados de retenção | Abra Estatísticas no Studio. O painel local usa contagens brutas da Data API. |

O painel atualiza `outputs/painel-canal.html` ao executar `channel_metrics.py`. O agendador chama essa leitura depois da fila. O YouTube Studio é a referência para horas públicas, visualizações qualificadas de Shorts e situação da monetização. [Programa de Parcerias](https://support.google.com/youtube/answer/72851?hl=pt-BR)
