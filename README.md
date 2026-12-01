# Dark Channel

Produza e agende vídeos autorais de geografia para o seu próprio canal do YouTube. O projeto reúne os quizzes do **Mapa em Pistas**, geração de voz em português brasileiro, animações locais, montagem de aulas com MoneyPrinterTurbo, calendário editorial e painel de desempenho. A demonstração local dispensa conta Google, chave de API e assinatura de geração de vídeo.

## Comece com o Codex

Abra este repositório no Codex e use o [prompt copiável](docs/REPRODUZIR_COM_CODEX.md). O primeiro resultado é um Short e um vídeo horizontal renderizados na pasta `outputs/piloto`, com o envio desligado.

## Rode o piloto

Use Python 3.12, FFmpeg e FFprobe no PATH. No Windows, o renderizador usa Segoe UI. No Linux e no macOS, instale também as fontes DejaVu Sans. O agendador incluído usa o Windows. Nas demais plataformas, rode o processador da fila manualmente.

~~~powershell
git clone https://github.com/millennium42/dark-channel.git
cd dark-channel
python -m venv .venv
$python = ".\.venv\Scripts\python.exe"
$env:DARK_CHANNEL_STATE_DIR = Join-Path (Get-Location).Path ".dark-channel-state"
& $python -m pip install -r requirements.txt
& $python -X utf8 narration.py
& $python -X utf8 channel.py pilot --narrate --output outputs/piloto
& $python -X utf8 -m unittest discover -s tests
~~~

No Bash use `python3.12 -m venv .venv`, `export DARK_CHANNEL_STATE_DIR="$PWD/.dark-channel-state"` e `.venv/bin/python` no lugar de `& $python`. O instalador de voz precisa de internet na primeira execução para baixar o modelo fixado. A narração e o vídeo são gerados no computador.

## Monte 53 semanas

O catálogo cobre 159 Shorts e 26 quizzes horizontais em 53 semanas. A agenda padrão distribui Shorts às segundas, quartas e sextas às 19h e um horizontal a cada dois domingos às 18h, horário de Brasília. Você pode editar títulos, descrições e horários antes de aprovar a versão final.

~~~powershell
# ID fictício para renderizar sem conta do YouTube.
$canal = "UCxxxxxxxxxxxxxxxxxxxxxx"
& $python -X utf8 channel.py plan --weeks 53 --channel-id $canal --narrate --output outputs/agenda-anual.json
& $python -X utf8 channel.py stage outputs/agenda-anual.json
& $python -X utf8 calendar_report.py outputs/agenda-anual.json
~~~

Para um ensaio rápido, use `--weeks 1` e outro nome de arquivo. A renderização em lote guarda MP4 verificados e reaproveita arquivos com a mesma revisão de conteúdo e voz. O calendário HTML local lista os vídeos preparados e abre seus MP4.

## Produza uma aula com MoneyPrinterTurbo

~~~powershell
& $python -X utf8 turbo.py data/aulas/sao-francisco.json outputs/estudio/sao-francisco
~~~

O roteiro de exemplo tem cinco capítulos e quinze trechos narrados. O Piper lê o texto em português brasileiro. O renderizador local anima os diagramas e o módulo do MoneyPrinterTurbo sincroniza, versiona e monta as cenas. Para incluir uma aula na agenda, passe também `--agenda` e `--horario` com uma data futura no formato `AAAA-MM-DDTHH:MM:SS-03:00`.

## Publique no seu canal

1. Use o [guia de configuração do YouTube](docs/YOUTUBE.md) para criar seu projeto Google Cloud, configurar OAuth e conectar o canal. Este repositório também oferece um [modelo de página pública](site/README.md) para o cadastro do aplicativo.
2. Troque o ID fictício pelo seu ID, revise o público, os horários e as descrições no calendário. Use `--visibility public` em uma nova agenda quando quiser publicação pública agendada. A opção `--upload-ahead` antecipa o envio dos arquivos mantendo os horários de publicação.
3. Execute `channel.py approve CAMINHO_DA_AGENDA.json` e confirme a frase apresentada no terminal. Execute `channel.py run` ou registre o [agendador do Windows](docs/OPERACAO.md).
4. Confira os estados em `channel.py status` e em `outputs/painel-canal.html`, gerado por `channel_metrics.py` após a conexão.

O envio depende da autorização da conta, do limite diário do canal e de uma máquina disponível. A receita segue as regras do [Programa de Parcerias](https://support.google.com/youtube/answer/72851?hl=pt-BR).

## Documentação

- [Arquitetura e formatos dos arquivos](docs/ARQUITETURA.md)
- [Operação, conferência e recuperação](docs/OPERACAO.md)
- [Catálogo, pautas e fontes](data/README.md)
- [Ferramentas e habilidades usadas](docs/FERRAMENTAS.md)
- [Escopo e critérios](SPEC.md)
- [Licença e procedência](THIRD_PARTY.md)

O repositório contém código, testes, roteiros e dados de exemplo. Autorizações, estado do canal, agendas de produção, relatórios e vídeos gerados ficam no computador de quem executar o projeto.
