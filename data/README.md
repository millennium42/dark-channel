# Catálogo de geografia

O catálogo inicial em `quiz_catalog.tsv` contém 42 Shorts de uma pergunta e quatro vídeos longos de cinco perguntas. A agenda anual usa também `annual_brasil.tsv`, `annual_mundo.tsv` e `annual_longos.tsv`, com pautas brasileiras, internacionais e episódios de cinco perguntas. A ordem dos episódios começa pelo catálogo inicial e intercala as pautas dos três arquivos anuais.

## Ampliar a fila

1. Acrescente as pautas mantendo a ordem dos episódios que já estão em uma agenda. O catálogo usa UTF-8, com colunas separadas por tabulação e o mesmo cabeçalho nos quatro arquivos. Use `short` na primeira coluna para um Short. Para um longo, use um identificador novo e repita-o nas cinco linhas consecutivas. Preencha o título apenas na primeira dessas linhas.
2. Use um identificador inédito para cada pergunta. Redija a pergunta, três pistas progressivas e uma explicação que ensine algo sobre a resposta. Para pauta de contorno, informe uma chave de `brazil_outlines.json`. Deixe a coluna vazia para uma pauta baseada em pistas.
3. Use um código de fonte de `SOURCES` em `quiz_content.py`. Se precisar de outra fonte, inclua seu nome e endereço oficial nessa lista. Confira os fatos na fonte antes de ativar a pauta.
4. Execute `python -m unittest discover -s tests -p test_quiz_content.py` e confira a primeira renderização da nova pauta.

Preserve os identificadores e a ordem de cada formato após gerar uma agenda. A sequência é independente para Shorts e longos, e a agenda confere se cada episódio ainda corresponde à pauta original. A dublagem lê os campos da pergunta, pistas, resposta e explicação. Escreva siglas, números e nomes de lugares pensando também no que se ouve.

## Fontes dos dados

- Os fatos do Brasil usam o Mapa Político e o Atlas Geográfico Escolar do IBGE, o IBGE Educa e o Atlas do Distrito Federal, conforme a pauta.
- As pautas internacionais usam o mapa informativo da ONU Geospatial. Apenas o conteúdo factual é consultado.
- Os contornos são derivados do conjunto Admin 1 de 10m da versão 5.1.2 do Natural Earth, filtrado para `adm0_a3 = BRA` e identificado pelo campo `iso_3166_2`. A arte usa anéis externos simplificados, com o norte voltado para cima e proporção ajustada pela latitude média. Os contornos têm finalidade de ilustração. [Dados de origem](https://github.com/nvkelso/natural-earth-vector/blob/v5.1.2/geojson/ne_10m_admin_1_states_provinces.geojson) · [Termos de domínio público](https://www.naturalearthdata.com/about/terms-of-use/)
