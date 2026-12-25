# ACHADOS ABERTOS — o que foi mapeado e ainda NÃO foi corrigido

Este arquivo é lido por `checar_alcance.py`, e **reprova a conferência**
enquanto houver item aberto sem motivo escrito.

## POR QUE ELE EXISTE

30/09. Varri a cadeia Studio → Gemini, achei treze defeitos, escrevi todos
numa lista minha, corrigi onze e **deixei dois**. Um deles — `_tem_fotos`
decidindo o texto do prompt pela chave da OpenAI — é uma das causas de
"produto nada a ver com o original", e ficou aberto por horas enquanto eu
relatava "APROVADO".

O dono perguntou: *"como me garante que não há outros erros que mapeou e não
tratou?"*. A resposta honesta é que eu não garanto por promessa. Os oito
verificadores guardam o CÓDIGO; nada guardava a minha LISTA. Achado anotado
num bilhete depende de eu lembrar — e à mão eu não faço igual duas vezes.

Então a lista deixa de ser bilhete e passa a ser trava, igual ao que esta
base já faz com as isenções (`MUDAS_POR_ESCOLHA`, `THREADS_SEM_TELA`): ou o
item é corrigido e sai daqui, ou fica com MOTIVO escrito de por que não foi.

## COMO USAR

Item aberto tem três linhas obrigatórias:

    ### <título curto>
    ONDE: arquivo:linha
    POR QUE AINDA NÃO: <motivo, com todas as letras>

Sem a linha `POR QUE AINDA NÃO`, a conferência reprova. "Esqueci" não é
motivo — mas é uma resposta honesta, e escrita ela para de ser esquecimento.

## ABERTOS

### Estoque: bipe durante a gravação se PERDE, e bipe + clique em outro modo não vira baixa (jornadas e Testador, 25/12)
ONDE: estoque_tela.py (a barra `est_bipe` e o `_ESCUTA`) · `checar_jornadas.py rajada` e `clique_no_meio`, com a latência padrão (0,9 s por gravação)
POR QUE AINDA NÃO: a correção é do Operacional (trabalho/bipe-saida-rapido). Medido na main: 6 bipes a cada 0,6 s viram 3 baixas (saldo −3); bipe e clique em 100 ms viram 0 baixa, sem aviso. As duas jornadas estão em `VERMELHAS_CONHECIDAS`. A latência real de produção o `medidor_tela` passa a medir.

### Seletores de navegação que desmarcam no clique (d do Testador, 25/12)
ONDE: checar_jornadas.py `SEGMENTADOS_PENDENTES` — 9 seletores em analise_metas, estoque_tela, placar, produtos_analise, promocoes_ml e relogio_ponto
POR QUE AINDA NÃO: cada tela tem dono de área; a regra trava seletor NOVO sem `on_change` e a lista só desce. Correção de cada um: o `_repor_selecao` do app.py:2024.

### Estoque: clicar no modo já aceso apaga a seleção e a tela cai na Entrada (jornadas, 25/12)
ONDE: estoque_tela.py:4860-4861 (`segmented_control` sem repor a seleção, `or MODOS[0]`) · `checar_jornadas.py modo_ativo`
POR QUE AINDA NÃO: a tela do Estoque está com o Operacional (trabalho/bipe-saida-rapido); levado à Triagem em 25/12. A jornada fica em `VERMELHAS_CONHECIDAS` e avisa quando ficar verde.

### Estoque: o bipe no «Incluir outro código de barras» vai para a barra e fecha o quadro (defeito 3 do dono, 25/12)
ONDE: estoque_tela.py `_codigos_do_painel` + `_ESCUTA` · `checar_jornadas.py ean`
POR QUE AINDA NÃO: a correção é do Operacional (trabalho/bipe-saida-rapido), ainda fora. Vermelho reproduzido na main em 25/12; fica em `VERMELHAS_CONHECIDAS`.

### [STAND-BY] Custo da API do Gemini no cartão pessoal do dono (25/10)
ONDE: Google Cloud › conta de faturamento "My Billing Account" (projetos Default Gemini Project, martinsousa-app, ms-studio-504813) · no código, todo leitor de `GEMINI_API_KEY`
POR QUE AINDA NÃO: o dono pediu só o registro. Cerca de R$ 980 em setembro e R$ 511 em outubro até agora, em lotes de R$ 120, 100% "Gemini API". Quando for tratar: (1) localizar onde o Gemini é chamado — qual app, qual chave, qual modelo; (2) estimar o custo por operação e apontar desperdício; (3) avaliar migrar para a API do Claude com os US$ 100/mês de créditos do plano Max. Sai daqui quando os três tiverem resposta.

### Trocar TODAS as chaves vazadas no ataque ao Railway (21/10)
ONDE: Railway › Produção MS Studio › Variables (e `STREAMLIT_SECRETS`) · lista de nomes em `chaves.py:30-43`, `extrato_inter_api.py:8-10`, `auth.py:220`
POR QUE AINDA NÃO: o Railway avisou por e-mail (22/10) que terceiros podem ter lido as variáveis de ambiente, e as chaves só podem ser geradas pelo dono, no painel de cada serviço. Ordem combinada: (1) IAs — Anthropic, OpenAI, Gemini; (2) conta de serviço do Google (`gcp_service_account`) e Microsoft (`MS_CLIENT_SECRET`); (3) Inter LG e MS (`INTER_*`, `INTER2_*`), Trello, Bling LG e MS, RHiD, `ML_CLIENT_SECRET`, `SERPAPI_KEY`, `gdrive_oauth`; (4) senhas do bloco `[usuarios]`. Gere a nova, ponha no Railway, espere o reinício e só então apague a antiga — apagar antes derruba o Studio. Junto: corrigir `ML_CLIENT_ID` para `4741972389289391`. Sai daqui quando o dono confirmar a troca de todas.

### [PENDENTE ITAÚ] API de extrato das 2 contas Itaú (2 CNPJs) — 09/12
ONDE: devportal.itau.com.br (fora do código) · no Studio, o arquivo novo `itau_api.py` (Otimização), no molde de `extrato_inter_api.py` + `inter_auto.py`; botão na tela em `extratos_tela.py` (Gestão)
POR QUE AINDA NÃO: o portal do Itaú está fora do ar ("Estamos evoluindo…", devportal.itau.com.br/indisponivel, print do dono em 09/12), e já tinha dado erro na primeira tentativa. O dono é Owner e Admin; o convite chegou em 13/10, e o Itaú já sabe que são 2 CNPJs e 2 contas. Quando voltar: (1) primeiro acesso e senha definitiva (guia, pág. 6-9); (2) baixar o Swagger da API `itau-vw9-api-account-statement-v1-externo` e passar a esta conversa, porque a documentação não abre sem login (403); (3) criar a aplicação com os 2 CNPJs, o produto Extratos Bancários e "qualquer IP", já que o Railway não tem IP fixo (pág. 24-26); (4) credencial de Produção: o Client ID e o Secret aparecem uma vez só e vão direto para o Railway (pág. 30); (5) o dono aprova o certificado no Bankline (até 7 dias) e o emite em 72 h (pág. 31-34); (6) avisar o Itaú com o ClientId. O certificado vale 365 dias, então o Studio tem de avisar 30 dias antes de vencer. Sai daqui quando a busca automática gravar o primeiro extrato do Itaú.

### Por que as oito peças do «Compasso Cortador Colorido» saíram erradas
ONDE: toda a cadeia · evidência em `log_imagem.py` (contexto do log)
POR QUE AINDA NÃO: a análise do dia 30/09 foi feita em cima do `.txt` do
histórico que o dono baixou, e aquele arquivo **misturava as rodadas de duas
pessoas** — o contexto do log era um global de processo, então o histórico de
um produto veio com peças de outro dentro, carimbadas com o nome de quem não
as gerou. O global foi corrigido (contexto por thread, com herança na criação
da thread), mas o log ANTIGO não se conserta: as linhas já gravadas continuam
com produto e usuário errados. A pergunta original — por que as peças dele
saíram com moldura, texto cortado e produto fora de escala — precisa ser
refeita com um histórico novo, gerado depois desta correção. Dito em voz alta
em vez de escondido: **eu afirmei que o plano estava misturado entre dois
produtos, e essa afirmação não se sustenta.** Ela saiu do log corrompido.

### A trava do plano misturado ficou pronta e foi retirada
ONDE: imagem.py:576 (`plano_misturado`) e o painel de confirmação
POR QUE AINDA NÃO: a função fica, e o aviso também — com um plano coerente ela
devolve `""` e não custa nada. O que saiu foi a TRAVA do botão Confirmar:
trancar a geração com base num defeito que eu não consigo mais provar é alarme
falso, e alarme falso ensina a desviar do alarme verdadeiro junto. A trava
volta no dia em que um plano real vier misturado.


### Com FOTOS, uma conta sem `gpt-image-*` continua caindo no reserva
ONDE: imagem.py:_chamar_openai_geracao
POR QUE AINDA NÃO: o caminho SEM fotos passou a funcionar com `dall-e-3` em
01/10 — a chamada agora lê na resposta de erro qual parâmetro o modelo recusou
e repete sem ele, em vez de mandar o que só a família `gpt-image-*` aceita.
O que continua aberto é o caso COM fotos: as três tentativas da OpenAI usam a
Responses API com `tools=[image_generation]` e `images.edit`, e o `dall-e-3`
não atende por ali nem aceita foto de referência. Com fotos ele falharia nas
três e cairia no Gemini do mesmo jeito — e o Gemini não aceita
`input_fidelity=high`, que é o que preserva o produto.

Isto NÃO tem conserto por código: nenhuma chamada faz um modelo aceitar foto
de referência que ele não aceita. A saída é a conta ter um `gpt-image-*`.
Enquanto não tiver, a régua de parecença (`medir_imagem.produto_diferente`)
reprova a peça repintada e manda refazer — é compensação, não conserto.

### A régua GEOMÉTRICA não vê a forma — mas a conferência de visão vê
ONDE: medir_imagem.py:produto_diferente e imagem.py:conferir_peca
POR QUE AINDA NÃO: corrijo aqui uma afirmação minha que estava incompleta e
assustava mais do que devia. A régua geométrica compara COR, e de fato não vê
forma. Mas ela não é a única conferência: `conferir_peca` olha a peça com
visão, lado a lado com as fotos do produto, e já pergunta pelo número de
alças, formato, acabamento, componentes e cor — e ela JÁ RODA em toda peça de
toda geração, pela porta única `revisar_tudo`.

O que falta de verdade é mais estreito: a conferência de visão depende da
ANTHROPIC_API_KEY e das fotos; sem uma das duas ela não roda e diz isso, e aí
só a régua de cor sobra. Nesse caso, produto da cor certa e formato errado
passa. Medir forma geometricamente não serve: testei preenchimento da caixa e
proporção, e a variação entre ângulos do MESMO produto (26 a 53 pontos) é
maior que a variação entre produtos DIFERENTES (5 pontos no pior caso).
Qualquer limite ou deixa passar a troca ou acusa o inocente.

### `_processar` duplicado: travado, ainda não unificado
ONDE: placar.py:_processar e placar_core.py:_processar
POR QUE AINDA NÃO: as duas estão VIVAS, em telas diferentes — o Painel de
Metas chama a do core, o Placar e mais quatro telas chamam a do placar. Elas já
discordaram em 330 pontos. Medido em 01/10: hoje concordam nas 25 chaves em
comum, em 18 cenários (450 comparações), e há guarda que reprova se voltarem a
discordar — então o estrago silencioso acabou.

A unificação de verdade não foi feita, e o motivo é medido: a do core é
superconjunto da do placar menos três chaves (`cards_pts`, `pausados_lista`,
`sem_membro_lista`), mas ela faz consultas EXTRAS ao Trello (ações do board,
movimentação, criadores de cartão) que o Placar hoje não paga. Fazer o placar
delegar deixaria a tela mais lenta — que é exatamente como uma tela desta base
já levou 15 segundos para abrir. O caminho certo é extrair o LAÇO COMUM para
uma função que as duas chamem, sem arrastar os extras junto; é mudança grande
na tela que decide bônus, e ela merece ser feita com o dono sabendo.


### Nove telas têm seletor cuja escolha nunca vai para a URL (15/12)
ONDE: estoque_tela.py (11 seletores), meu_desempenho.py (os de dentro das
sub-abas), visao_geral.py (3), relogio_ponto.py (2), imagem.py (2),
admin.py (2), placar.py (1), promocoes_ml.py (1), visao_faturamento.py (1)
POR QUE AINDA NÃO: a demanda de 15/12 era a NAVEGAÇÃO — seção, aba e
sub-aba —, e essas três camadas estão corrigidas e travadas por
`checar_alcance`. Os seletores de dentro das telas (o modo do Estoque, a
face de um gráfico, o mês de um relatório) são outra decisão: alguns é bom
que voltem ao padrão a cada visita, outros não, e isso é escolha do dono,
tela por tela. Mexer nos 11 do `estoque_tela.py` agora também colide com a
frente de Estoque, que subiu duas branches em 15/12. Fica mapeado para o
dono decidir quais devem sobreviver à recarga.


### O teto mensal de ociosidade continua em %, e não em minutos (17/12)
ONDE: explicacao_metas.py:56 (`OCIO_META_NORMAL = 10`), analise_metas.py:3382
(`LIMITE_OCIOSIDADE_PCT`, agora lendo de lá) · a folga do dia em
placar_core.py:1955 e `folga_ocio_dia`
POR QUE AINDA NÃO: a demanda pedia trocar o teto de 10% por "60 min × dias
cobrados no mês". Abrindo o código, a folga de 1h por dia JÁ EXISTE e JÁ é
descontada, dia a dia, dos dois lados da conta (`relogio_ponto.py:1309-1310`,
desde que a pausa pessoal nasceu) — é exatamente a regra que o dono ditou. Os
dois caminhos possíveis MUDAM quem passa na meta: aplicar o teto em minutos
POR CIMA do desconto dá 60 min de folga + 60 min de teto = 2h por dia (afrouxa);
tirar o desconto e deixar só o teto de 60 min × dias aperta de ~102 para 60 min
por dia. E a MAXX, que hoje tem 5%, não tem equivalente em minutos na demanda.
Mexer em número que decide bônus sem o dono saber é o que esta regra existe
para impedir, então a folga ficou configurável e visível (tela, Trello, textos)
e o TETO ficou como estava. Sai daqui quando o dono disser qual dos dois ele
quer — e com quanto na MAXX.
