# Reproduza com o Codex

Pré-requisitos do piloto incluem Python 3.12, FFmpeg e FFprobe. No Linux e no macOS, disponibilize as fontes DejaVu Sans. O modelo de voz é baixado na primeira execução. Para publicar, use uma conta Google e um canal próprios.

1. Clone `https://github.com/millennium42/dark-channel.git` e abra a pasta no Codex.
2. Cole o prompt abaixo. O piloto e a agenda de ensaio podem ser conferidos antes de configurar o YouTube.

~~~text
Reproduza o Dark Channel neste checkout seguindo AGENTS.md e README.md.
Detecte meu sistema e confira Python 3.12, FFmpeg e FFprobe. Use um ambiente
virtual e defina DARK_CHANNEL_STATE_DIR em uma pasta local isolada deste ensaio.
Instale requirements.txt, rode a suíte de testes e verifique a voz fixada com
narration.py. Gere um Short e um vídeo horizontal em português brasileiro com
channel.py pilot --narrate. Use FFprobe para conferir ambos e mostre onde abrir.

Gere uma agenda local de uma semana com o ID fictício de exemplo do README.
Prepare os três Shorts dessa agenda e gere o HTML com calendar_report.py.
Se tudo passar, renderize a aula de São Francisco com turbo.py e confira o MP4.

Deixe qualquer conexão ao Google, criação de agendador e envio para uma etapa
posterior. Antes de publicar, peça o meu canal, mostre a agenda final e solicite
a minha autorização para o lote. Não use credenciais de outro projeto ou canal.
Informe os comandos que passaram e os pontos que meu sistema deixou pendentes.
~~~

A saída esperada inclui dois pilotos, três Shorts em uma agenda de teste, um calendário HTML e uma aula horizontal. Os testes usam simulações nos pontos que dependem da API. A validação da própria conta vem depois, no [guia do YouTube](YOUTUBE.md).
