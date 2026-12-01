# Arquitetura

~~~mermaid
flowchart LR
  Q["Catálogo de quizzes"] --> A["Agenda datada"]
  Q --> V["Pillow e FFmpeg"]
  T["Roteiro de aula"] --> P["Piper e cenas animadas"]
  P --> M["MoneyPrinterTurbo"]
  M --> A
  V --> C["MP4 local"]
  M --> C
  A --> R["Revisão e autorização"]
  C --> E["Fila de envio"]
  R --> E
  E --> Y["YouTube Data API"]
  Y --> D["Painel local"]
~~~

## Componentes

| Arquivo | Responsabilidade |
| --- | --- |
| `quiz_content.py` e `data/*.tsv` | Perguntas, contornos, pistas, respostas, descrições e fontes |
| `render_video.py` e `narration.py` | Imagem, animação, voz e validação dos MP4 |
| `turbo.py` e `vendor/moneyprinterturbo` | Cenas narradas com diagrama, montagem e revisão de aulas |
| `channel.py` | Agenda, hash de aprovação, fila, preparo local e regras de janela |
| `calendar_report.py` | Agenda HTML local com descrição e link para os arquivos preparados |
| `youtube_upload.py` | OAuth desktop, confirmação do canal, upload retomável e revogação |
| `channel_metrics.py` | Painel local com estado dos envios e contagens da Data API |
| `scheduler.ps1` | Execução no login e três vezes por dia no Windows |
| `site/` | Modelos estáticos de página inicial e política de privacidade |

## Contratos de entrada

Cada quiz é identificado por `variant` (`short` ou `long`) e `sequence`. Um Short tem uma pergunta. Cada quiz horizontal tem cinco perguntas. Cada pergunta tem três pistas, uma solução comentada e fontes.

Um roteiro de aula em `data/aulas/` usa `id`, `title`, `description`, `sources` e `scenes`. As fontes têm `title` e `url` HTTPS. Cada cena tem `id`, `title`, `labels`, `caption` e `narration`. Use três rótulos e três parágrafos de narração separados por uma linha em branco. A entrada do rótulo é sincronizada com o trecho correspondente.

A agenda JSON registra `channel_id`, `visibility`, `made_for_kids`, `episodes` e, quando usado, `upload_ahead`. Em cada episódio, `scheduled_brt` usa o formato ISO 8601 com `-03:00`. A agenda registra um hash de conteúdo. Aulas registram também o SHA-256 do MP4. Edite título e descrição antes de aprovar. Se mudar o conteúdo de um episódio, gere uma nova agenda e reveja a publicação.

## Estados e destino

`approve` confirma o ID do canal com o Google e grava um recibo com o hash de toda a agenda. `run` reconfere esse hash antes de iniciar. Uma aula aprovada só segue para envio se os bytes do MP4 coincidirem.

O upload retomável conserva um diário por episódio. As tentativas posteriores reutilizam a mesma sessão quando disponível. O episódio com recibo de envio fica fora de novos uploads. O painel consulta a API para mostrar a visibilidade que o YouTube devolve.

O vídeo com destino público é enviado privado, com `publishAt` correspondente ao horário aprovado. A fila tem controle de concorrência e registra uma suspensão de 24 horas quando o YouTube retorna `uploadLimitExceeded`. O [guia de operação](OPERACAO.md) explica como tratar datas vencidas e respostas inconclusivas.
