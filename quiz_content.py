"""Catálogo local de quizzes de geografia com roteiro e fontes."""

import csv
from itertools import chain, groupby, zip_longest
import json
import re
from pathlib import Path


DATA = Path(__file__).resolve().parent / "data"
SOURCES = {
    "ibge": ("IBGE, Mapa Político do Brasil", "https://www.ibge.gov.br/geociencias/cartas-e-mapas/mapas-de-referencia/2308-np-politico/15816-politico.html"),
    "df": ("Atlas do Distrito Federal, localização geográfica", "https://atlas.ipe.df.gov.br/?cat=162"),
    "onu": ("ONU Geospatial, mapa do mundo", "https://www.un.org/geospatial/en/content/map-world-1"),
    "atlas": ("IBGE, planisfério físico do Atlas Geográfico Escolar", "https://anda.ibge.gov.br/images/atlas/mapas_mundo/mundo_planisferio_fisico.pdf"),
    "linhas": ("IBGE Educa, paralelos e meridianos", "https://educa.ibge.gov.br/professores/educa-atividades/17650-linhas-imaginarias.html"),
    "natural-earth": ("Contornos adaptados de Natural Earth, domínio público", "https://www.naturalearthdata.com/about/terms-of-use/"),
    "br-fisico": ("IBGE, Mapa Físico do Brasil", "https://geoftp.ibge.gov.br/produtos_educacionais/atlas_educacionais/atlas_geografico_escolar/mapas_do_brasil/mapas_nacionais/fisico/brasil_fisico.pdf"),
    "br-extremos": ("IBGE Educa, Pontos extremos", "https://educa.ibge.gov.br/criancas/voce-sabia/23101-pontos-extremos.html"),
    "br-biomas": ("IBGE, Biomas e Sistema Costeiro-Marinho", "https://www.ibge.gov.br/geociencias/cartas-e-mapas/informacoes-ambientais/15842-biomas.html"),
    "br-ana": ("ANA, Mapas das Regiões Hidrográficas", "https://www.gov.br/ana/pt-br/todos-os-documentos-do-portal/documentos-spr/mapas-regioes-hidrograficas"),
    "br-parques": ("ICMBio, Lista dos parques nacionais", "https://www.gov.br/icmbio/pt-br/assuntos/unidades-de-conservacao/parna/lista-dos-parques-nacionais"),
    "br-patrimonio": ("Iphan, Lista do Patrimônio Mundial", "https://www.gov.br/iphan/pt-br/patrimonio-cultural/internacional/reconhecimento-internacional-1/lista-do-patrimonio-mundial-cultural-e-natural-1972"),
    "br-fronteiras": ("IBGE, Faixa de fronteira e cidades gêmeas", "https://www.ibge.gov.br/geociencias/organizacao-do-territorio/estrutura-territorial/24073-municipios-da-faixa-de-frontei-ra.html"),
    "br-cartografia": ("IBGE, Dicionário cartográfico", "https://www.ibge.gov.br/geociencias/metodos-e-outros-documentos-de-referencia/vocabulario-e-glossarios/16496-dicionario-cartografico.html"),
    "br-marinha": ("Marinha, Pesquisas nas ilhas oceânicas", "https://www.marinha.mil.br/secirm/psrm/ilhasoceanicas"),
    "br-cidades": ("IBGE Educa, Mapas do Brasil e das UFs", "https://educa.ibge.gov.br/jovens/material-de-estudo/mapas/22709-mapas.html"),
    "br-alter": ("Prefeitura de Santarém, Praias", "https://turismo.santarem.pa.gov.br/noticias/turismo/praias-de-santarem-registram-aumento-no-fluxo-de-turistas-durante-o-periodo-de-ferias-icjgok"),
    "br-petar": ("Fundação Florestal de São Paulo, Guia do PETAR", "https://guiadeareasprotegidas.sp.gov.br/ap/parque-estadual-turistico-do-alto-ribeira-petar/"),
    "br-jalapao": ("Ministério do Turismo, Jalapão", "https://www.gov.br/turismo/pt-br/assuntos/ultimas-noticia/jalapao-os-encantos-do-deserto-das-aguas-1/"),
    "br-catimbau": ("INSA, Parque Nacional do Catimbau", "https://www.gov.br/insa/pt-br/assuntos/noticias/parque-nacional-do-catimbau-e-ponto-de-visitacao-da-vi-expedicao-do-semiarido/"),
    "br-dnit": ("DNIT, Atlas Aquaviário", "https://www.gov.br/dnit/pt-br/assuntos/aquaviario/atlas-aquaviario/Atlas_VF_Abril_2022.pdf"),
    "br-lagoas": ("DNIT, Hidrovia do Mercosul", "https://www.gov.br/dnit/pt-br/assuntos/aquaviario/antiga-daq/hidrovia-do-mercosul"),
    "br-mangue": ("ICMBio, Atlas dos Manguezais", "https://www.gov.br/icmbio/pt-br/centrais-de-conteudo/publicacoes/atlas-1/atlas_dos_manguezais_do_brasil.pdf"),
    "politico-mundo": ("IBGE, Planisfério Político", "https://educa.ibge.gov.br/images/mapas/pdf/mundo-divisoes-politicas-e-regionais-planisferio-politico-p-38.pdf"),
    "fisico-mundo": ("IBGE, Planisfério Físico", "https://geoftp.ibge.gov.br/produtos_educacionais/atlas_educacionais/atlas_geografico_escolar/mapas_do_mundo/fisico/mundo_planisferio_fisico.pdf"),
    "usgs-tectonic": ("USGS, This Dynamic Earth", "https://pubs.usgs.gov/gip/dynamic/understanding.html"),
    "usgs-pangeia": ("USGS, Abertura do Oceano Atlântico", "https://pubs.usgs.gov/gip/dynamic/historical.html"),
    "noaa-tides": ("NOAA, Marés e correntes", "https://oceanservice.noaa.gov/facts/tidescurrents.html"),
    "unesco-world": ("UNESCO, Lista do Patrimônio Mundial", "https://whc.unesco.org/en/list/"),
}
FIELDS = [
    "episodio", "id", "contorno", "titulo", "pergunta", "pista_1",
    "pista_2", "pista_3", "resposta", "explicacao", "fonte",
]


class CatalogExhausted(LookupError):
    """A sequência pediu mais uma pauta após o fim do catálogo."""


def _annual_rows():
    def rows(path):
        with path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file, delimiter="\t", quoting=csv.QUOTE_NONE)
            if reader.fieldnames != FIELDS:
                raise ValueError(f"Cabeçalho inesperado em {path.name}.")
            yield from reader

    paths = [DATA / name for name in ("annual_brasil.tsv", "annual_mundo.tsv", "annual_longos.tsv")]
    groups = [groupby(rows(path), lambda row: row["id"] if row["episodio"] == "short" else row["episodio"])
              for path in paths if path.is_file()]
    for turn in zip_longest(*groups):
        for group in turn:
            if group is not None:
                yield from group[1]


def _read_catalog() -> dict[str, list[dict]]:
    outlines = json.loads((DATA / "brazil_outlines.json").read_text(encoding="utf-8"))
    episodes = {"short": [], "long": []}
    seen_ids = set()
    seen_questions = set()
    seen_titles = set()
    long_groups = set()
    latest_long = None
    with (DATA / "quiz_catalog.tsv").open(encoding="utf-8", newline="") as file:
        rows = csv.DictReader(file, delimiter="\t", quoting=csv.QUOTE_NONE)
        if rows.fieldnames != FIELDS:
            raise ValueError("Cabeçalho do catálogo de quizzes inesperado.")
        for row_number, row in enumerate(chain(rows, _annual_rows()), start=2):
            group, item_id, outline_key, title, question, clue1, clue2, clue3, answer, explanation, source = (
                row.get(field) for field in FIELDS
            )
            if None in row or any(value is None or value != value.strip() for value in row.values()):
                raise ValueError(f"Linha {row_number} do catálogo inválida.")
            if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", group) or not re.fullmatch(
                r"[a-z0-9]+(?:-[a-z0-9]+)*", item_id
            ):
                raise ValueError(f"Identificador inválido no catálogo, linha {row_number}.")
            if item_id in seen_ids or question.casefold() in seen_questions:
                raise ValueError(f"Pergunta repetida no catálogo: {item_id}.")
            texts = ((question, 110), (clue1, 125), (clue2, 125), (clue3, 125), (answer, 55), (explanation, 280))
            if any(not 0 < len(value) <= limit for value, limit in texts) or source not in SOURCES:
                raise ValueError(f"Texto ou fonte inválida no item {item_id}.")
            if len({clue1.casefold(), clue2.casefold(), clue3.casefold()}) != 3:
                raise ValueError(f"Pistas repetidas no item {item_id}.")
            if outline_key and outline_key not in outlines:
                raise ValueError(f"Contorno inexistente para {item_id}: {outline_key}.")
            seen_ids.add(item_id)
            seen_questions.add(question.casefold())
            item = {
                "id": item_id,
                "kind": "map" if outline_key else "clues",
                "question": question,
                "clues": [clue1, clue2, clue3],
                "answer": answer,
                "explanation": explanation,
                "source": SOURCES[source][1],
                "outline": outlines.get(outline_key),
            }
            variant = "short" if group == "short" else "long"
            starts_episode = variant == "short" or group != latest_long
            if starts_episode:
                if not title or len(title) > 100 or "<" in title or ">" in title or title.casefold() in seen_titles:
                    raise ValueError(f"Título inválido ou repetido no item {item_id}.")
                seen_titles.add(title.casefold())
                key = item_id if variant == "short" else group
                episodes[variant].append({
                    "id": f"geo-{variant}-{key}",
                    "variant": variant,
                    "title": title,
                    "items": [],
                    "sources": {},
                })
                if variant == "long":
                    if group in long_groups:
                        raise ValueError(f"As perguntas do episódio {group} precisam ficar juntas.")
                    long_groups.add(group)
                    latest_long = group
            elif title:
                raise ValueError(f"Use um título só na primeira pergunta de {group}.")
            episode = episodes[variant][-1]
            episode["items"].append(item)
            episode["sources"][source] = SOURCES[source]
            if outline_key:
                episode["sources"]["natural-earth"] = SOURCES["natural-earth"]

    if any(len(episode["items"]) != 5 for episode in episodes["long"]):
        raise ValueError("Cada episódio longo precisa ter cinco perguntas.")
    for variant, entries in episodes.items():
        for episode in entries:
            intro = (
                "Descubra o lugar com três pistas e veja a explicação no final."
                if variant == "short"
                else "Cinco desafios de geografia com pistas e uma explicação em cada resposta."
            )
            if episode["id"].startswith(("geo-short-ab-", "geo-short-aw-", "geo-long-ab-", "geo-long-aw-", "geo-long-aa-")):
                intro = episode["items"][0]["question"] + (
                    " Cinco rodadas nesta edição." if variant == "long" else ""
                )
            lines = [f"{label} — {url}" for label, url in episode.pop("sources").values()]
            episode["description"] = intro + "\n\nFontes\n" + "\n".join(lines)
    return episodes


def catalog_capacity() -> dict[str, int]:
    """Quantidade de episódios disponíveis por formato."""
    return {variant: len(episodes) for variant, episodes in _read_catalog().items()}


def build_episode(sequence: int, variant: str = "short") -> dict:
    """Retorna o episódio da posição informada, começando por 1."""
    if type(sequence) is not int or sequence < 1:
        raise ValueError("A sequência deve ser um inteiro positivo.")
    if variant not in ("short", "long"):
        raise ValueError("Formato deve ser short ou long.")
    episodes = _read_catalog()[variant]
    if sequence > len(episodes):
        raise CatalogExhausted(f"O catálogo {variant} tem {len(episodes)} episódios. Adicione pautas antes de continuar.")
    return episodes[sequence - 1]
