# Escopo do Dark Channel

Projeto para produzir quizzes e aulas autorais de geografia em português brasileiro. O Mapa em Pistas é o exemplo editorial. Cada instalação usa seu próprio canal e suas próprias credenciais.

## Aceite

- Gerar localmente um MP4 vertical e um horizontal, com textos legíveis, som próprio e respostas verificáveis.
- Produzir um calendário de 53 semanas com três Shorts semanais e um vídeo horizontal a cada duas semanas. Conferir títulos, descrições, fontes e horários antes de autorizar o lote anual.
- Renderizar os episódios pendentes com narração em português brasileiro, pistas na tela e movimentos de mapa sincronizados. Validar o formato e a duração dos MP4 antes de disponibilizá-los.
- Fazer o envio autorizado pelo proprietário do canal, com visibilidade escolhida, agendamento explícito e credenciais fora do projeto.
- Retomar falhas de transporte pelo mesmo envio quando possível. Em resultado inconclusivo, impedir um segundo upload do episódio.
- Executar no Windows enquanto houver material autorizado e conexão com o canal. Após atingir o limite de envios do YouTube, retomar nas próximas execuções elegíveis. Permitir pausar e verificar fila, envio e falha.
- Validar produção local e transporte simulado. Confirmar OAuth, canal de destino e vídeo agendado com a conta real assim que houver conexão e consentimento.
- Montar uma aula horizontal com Piper, animação e MoneyPrinterTurbo a partir de um roteiro JSON.
- Acompanhar a fila e as contagens oficiais da Data API em um painel local.
- Reproduzir o piloto e uma agenda curta em um checkout limpo, com estado isolado e sem credenciais.

## Escolhas

| Necessidade | Escolha | Verificação |
| --- | --- | --- |
| Pautas com fontes | Catálogo local e lógica determinística em Python | Testar unicidade das perguntas, capacidade, fontes e estabilidade dos IDs |
| Vídeo sem assinatura | Pillow e FFmpeg no Windows | Abrir amostras renderizadas e verificar codec, dimensões e duração |
| Postar no YouTube | YouTube Data API v3, OAuth de aplicativo desktop do proprietário | Teste sem rede primeiro. A API autenticada exige a conta e as credenciais do proprietário |
| Cadência recorrente | Agendador de Tarefas do Windows e calendário em hora de Brasília | Registrar a tarefa e conferir ação, gatilhos e execução local |
| Controle editorial | Agenda editável com mídia vinculada ao conteúdo aprovado | Testar rejeição de alteração posterior e bloqueio sem aprovação |

A operação local utiliza o PC existente, sem assinatura de geração de vídeo ou serviços de IA. O PC deve estar ligado, com a sessão do Windows disponível e acesso à internet para enviar. Dados armazenados incluem fatos públicos, vídeos renderizados e registros locais de upload. O token OAuth permanece no perfil do proprietário. O YouTube recebe os vídeos, seus metadados e os horários autorizados. Engajamento artificial, cópia de material de terceiros e garantia de receita ficam fora do projeto.
