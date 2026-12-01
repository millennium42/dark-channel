# Instruções para o Codex

- Comece em `README.md` e siga `docs/REPRODUZIR_COM_CODEX.md` para validar a instalação.
- Use `DARK_CHANNEL_STATE_DIR` absoluto e isolado nos ensaios. Preserve qualquer agenda, mídia ou estado real já existente no perfil.
- Teste primeiro a produção local. O envio ao YouTube exige o canal e o lote indicados pelo usuário e sua autorização explícita.
- Trate `outputs/`, a pasta de estado, autorizações, segredos e URLs de sessão de upload como dados locais. Publicações do código devem passar por uma revisão dos arquivos rastreados.
- Verifique mudanças com `python -X utf8 -m unittest discover -s tests`. Para mídia, use também FFprobe e confira pelo menos um trecho visual.
- Preserve o vínculo entre agenda, fonte, MP4 e recibos. Se um resultado de upload for inconclusivo, confira o YouTube Studio antes de repetir a operação.
- Consulte fontes primárias para dados editoriais. Registre procedência e licença de qualquer mídia, voz ou módulo incorporado.
