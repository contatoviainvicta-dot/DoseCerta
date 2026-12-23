# Permissões e acesso institucional

Como o Dose Certa decide quem pode o quê. Vale para a tela, para os serviços e para o banco.

## Três coisas separadas

| Dimensão | O que é | Onde fica |
|---|---|---|
| **Vínculo** | A relação com uma pessoa ou instituição | `permissoes_paciente` (convite do paciente) e `organizacao_membros` (instituição) |
| **Papel** | A função dentro de cada vínculo | Coluna `papel` de cada vínculo |
| **Permissão** | O que exatamente pode fazer | Lista por vínculo, com teto por papel conferido no banco (arquivo 26) |

Não existe "papel global" na conta. Uma pessoa pode ser familiar da mãe, cuidadora numa clínica e paciente
dos próprios remédios ao mesmo tempo, e cada contexto é conferido separadamente. A escolha de perfil do
onboarding (Paciente, Familiar, Profissional) não dá permissão nenhuma.

## Matriz

| Quem | Criar instituição | Administrar instituição | Ver área institucional | Dados de saúde de pacientes da instituição | Acompanhar pacientes |
|---|---|---|---|---|---|
| Paciente | Não | Não | Só "Que atendem você" (autorizar ou retirar) | — | — |
| Familiar | Não | Não | Não | Não | O que o paciente liberar |
| Cuidador individual | Não | Não | Não | Não | O que o paciente liberar (sem alterar a receita) |
| Profissional da instituição | Não | Não | "Onde você trabalha" e sair | Só de quem foi atribuído a ele e autorizou, dentro do teto do papel | Igual |
| Administrador da instituição | Só com autorização da plataforma | Sim, só na própria | Sim, só na própria | Não | Só com vínculo próprio |
| Autorizado pela plataforma | Sim | Só nas que criou | Só nas dele | Não | — |
| Administrador da plataforma | Sim | Não entra nos painéis. Ativa/desativa instituições e autoriza quem cria | Lista com nomes e números | Não | — |

## Regras

- Ninguém concede permissão a si mesmo (`plataforma_conceder` recusa o próprio e-mail).
- Entrar numa instituição não dá poder de administrador: o papel vem do convite feito pelo administrador.
- Acompanhar pacientes não dá acesso institucional.
- Cada administrador só atua na própria instituição: o banco confere o vínculo em cada função (`org_exigir_admin`).
- O administrador da plataforma é gravado **só pelo SQL Editor**. O servidor do app só tem permissão de leitura nessa tabela.
- Instituição desativada: membros perdem o acesso aos pacientes na hora, painel e códigos param. Nada é apagado.
- Na dúvida (banco fora do ar, arquivo 32 não rodado, modo demonstração), a resposta é **não**.

## Onde está cada conferência

| Camada | Arquivo |
|---|---|
| Banco | `database/23_organizacoes.sql` (instituições), `database/26_teto_papeis.sql` (teto por papel), `database/32_plataforma.sql` (criar instituição e plataforma) |
| Serviços | `services/plataforma.py` (um lugar só para "pode criar?" e "é da plataforma?"), `services/organizacoes.py`, `services/autorizador.py` |
| Telas | `views/organizacao.py` (cartão e painel), `views/plataforma.py`, `views/onboarding.py` (opção "Vou administrar") |

## Identidade

As funções do banco recebem a conta (`p_ator`) do **servidor** do Streamlit, que lê a sessão guardada no banco.
O navegador nunca fala com o banco: as chaves públicas (anon/authenticated) não têm acesso a tabelas nem a funções
(arquivo 28, conferido pela verificação 25). `auth.uid()` não se aplica porque o app usa login próprio; trocar o
login exige um plano de migração separado (`docs/ESTUDO_SUPABASE_AUTH.md`).

**Limite conhecido:** se a chave `service_role` vazar, quem a tiver pode chamar as funções em nome de qualquer
conta. Por isso ela fica só nos Secrets do Streamlit, nunca no GitHub.

## Testes (`tests/test_autorizacao.py` e `tests/test_plataforma.py`)

| Cenário | O que é testado |
|---|---|
| A — Paciente | Usa a própria área e cadastra remédio; não cria, não vê e não administra instituição (direto no banco); não usa funções da plataforma |
| B — Familiar | Vê o paciente conforme as permissões; sem vínculo, nada; não cria, não vê e não administra instituição, nem a do paciente que acompanha |
| C — Cuidador individual | Registra dose, não altera receita; não vira administrador; código inventado não faz entrar em instituição |
| D — Profissional | Só vê paciente atribuído **e** autorizado, dentro do teto do papel; não administra a própria nem acessa outra; não se promove (convite de administrador recusado, novo convite não troca o papel) |
| E — Administrador da instituição | Administra a própria; recusado em todas as funções da outra, inclusive trocando ids de equipe, membro, paciente, convite e atribuição; não vê dados de saúde; não assume a plataforma |
| F — Administrador da plataforma | Faz só as operações globais; não entra nos painéis nem vê pacientes; não vem da escolha de perfil, do nome nem de gravação pelo app |
| Violações | Chaves públicas (anon/authenticated) sem acesso a tabelas e funções; nenhuma função do app aberta ao público; nenhuma função muda papel de membro; ids inventados recusados; telas abertas pelo endereço (`?aba=organizacao`, `?aba=plataforma`) não mostram nada (roteiro de navegador) |

### Falha conhecida (leve)

`org_remover_membro`: quem **não** faz parte de uma instituição consegue "sair" dela chamando a função direto.
Ninguém é removido e nada é exposto, mas fica um registro falso ("membro removido") na atividade daquela
instituição. Só dá para fazer com a chave do servidor (a tela sempre usa as instituições da própria pessoa).
O teste `test_violacao_sair_de_instituicao_alheia_nao_suja_a_auditoria` está marcado como falha conhecida
até a correção (arquivo 33, aguardando aprovação).
