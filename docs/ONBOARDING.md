# Onboarding (configuração inicial guiada)

Passo a passo que toda conta **nova** faz ao entrar pela primeira vez. Contas que já usavam o app não
são obrigadas a passar por ele; podem rever quando quiserem em **Rede › Configuração inicial**.

## Os três caminhos

```
Entrar/criar conta → Boas-vindas → "Como você vai usar o DoseCerta?"
├─ Paciente      → Sobre você → Seus remédios → Sua rotina → Rede de cuidado → Telegram → Pronto (Início)
├─ Familiar      → Sobre você → "O que você quer fazer?"
│                    ├─ Acompanhar uma pessoa → Código → O que você pode fazer → Central → Pronto (Central)
│                    └─ Cuidar dos meus remédios → segue o caminho do Paciente a partir de "Seus remédios"
└─ Profissional  → Sobre você → "Como você vai trabalhar?"
                     ├─ Código de instituição ┐
                     ├─ Código de paciente    ┴→ Código → Seus pacientes → Central → Pronto (Central)
                     ├─ Administrar instituição → Sua instituição → Pronto (painel da instituição)
                     └─ Ainda não tenho código → Pronto (Início)
```

| Etapa | Obrigatória? | Reaproveita |
|---|---|---|
| Boas-vindas, Como você vai usar, Sobre você | Sim | — |
| O que você quer fazer (familiar), Como você vai trabalhar (profissional) | Sim | — |
| Seus remédios | Não | Janela "Adicionar remédio" (`ui/dialogos.novo_medicamento`) e dados de exemplo |
| Sua rotina | Não | Campos `alerta_sonoro` e `lembrete_agua` do perfil |
| Rede de cuidado | Não | Bloco de convite (`views/compartilhar.bloco_convite`) |
| Telegram | Não | `views/telegram.render` |
| Código | Não | `aceitar_codigo`, `cartao_convite`, `form_codigo` (convite de família e de instituição) |
| O que você pode fazer / Seus pacientes | Não (só leitura) | `services/contexto.montar` (permissões conferidas no banco) |
| Sua instituição | Não | `views/organizacao.cartao` |
| Central | Não (só explicação) | — |
| Pronto | Sim | — |

**Botões:** Continuar, Voltar, Pular (nas etapas opcionais) e **Continuar depois**. Este último aparece depois
das etapas obrigatórias: a pessoa já usa o app, e o Início mostra o cartão "Continue a configuração".

## Regras

1. O perfil escolhido **muda só as telas**. Nunca dá permissão: o acesso vem do convite do paciente ou da
   autorização que ele dá à instituição (e, na instituição, da atribuição feita pelo administrador).
2. O onboarding é sempre da **conta logada** (o `usuario_id` vem da sessão do servidor). Ninguém faz o onboarding
   de outra pessoa, e trocar de paciente não muda o progresso.
3. Não altera receita, não cadastra remédio por conta própria e não duplica dados: remédios, alergias e
   sinais continuam nas tabelas de sempre.
4. "Concluído" só é marcado na tela **Pronto**, com as etapas obrigatórias feitas.
5. `perfis.iniciado_em` continua significando "começou o acompanhamento das doses" (relatórios e lembrete de
   água contam a partir dele). Só o caminho do Paciente o grava; familiar e profissional nunca.
6. Telegram é opcional. Pular etapa opcional não bloqueia nada.
7. Convite aberto pelo link numa conta nova **pede confirmação** dentro do passo a passo. Contas antigas:
   comportamento de antes.

## Onde fica guardado

Tabela `onboarding` (arquivo `database/31_onboarding.sql`): uma linha por conta, com `perfil`, `etapa_atual`,
`etapas_concluidas`, `etapas_puladas`, `concluido_em`, `adiado_em`, `origem`, `criado_em` e `atualizado_em`.
Sem dados de saúde e sem acesso pelas chaves públicas (RLS ligado).

O histórico (perfil escolhido, conclusão, reabertura) vai para a auditoria que já existe
(`onboarding_perfil`, `onboarding_concluido`, `onboarding_reaberto`), também sem dados de saúde.

**Contas antigas (sem linha na tabela):**

| A conta… | Fica |
|---|---|
| tem `iniciado_em` (já usava como paciente) | concluída, perfil paciente |
| acompanha alguém | concluída, perfil familiar |
| faz parte de uma instituição (ou administra) | concluída, perfil profissional |
| nada disso | começa o onboarding |

A linha é criada já na **criação da conta**: assim, quem cria a conta por um link de convite também passa pela
configuração, mesmo já acompanhando alguém.

## Quando algo falha

| Situação | O que acontece |
|---|---|
| Arquivo 31 não rodado | O app usa a tela de boas-vindas antiga |
| Banco fora do ar ao abrir | "Não consegui conferir seu acesso…" com **Tentar de novo**. Nunca conclui por engano |
| Banco fora ao tocar num botão | "Não consegui salvar agora…". A etapa não avança; o que já foi feito fica guardado |
| Banco fora ao carregar uma etapa | "Não consegui carregar esta etapa…" com **Tentar de novo** |
| Código errado, vencido ou já usado | "Código errado, vencido ou já usado. Peça um código novo…" |
| Acesso retirado no meio | A pessoa some da lista; o passo a passo segue sem erro |

## Arquivos

| Arquivo | Papel |
|---|---|
| `core/onboarding.py` | Etapas de cada perfil, obrigatórias, próxima/anterior, pular, contas antigas (sem banco) |
| `services/onboarding.py` | Carregar, avançar, pular, adiar, retomar, concluir, auditoria; listas de pessoas e instituições |
| `views/onboarding.py` | As telas, o cartão "Continue a configuração", o Início de quem só acompanha e o cartão em Rede |
| `app.py` | Decide entre onboarding, Início de quem só acompanha e telas normais |
| `tests/test_onboarding.py` | Testes (lista abaixo) |

## Testes obrigatórios e onde estão

| Cenário | Teste automático (`tests/test_onboarding.py`) | Conferido no navegador |
|---|---|---|
| Paciente novo | `test_paciente_novo_percorre_pula_e_conclui` | Sim |
| Familiar novo | `test_familiar_novo_aceita_convite_e_ve_permissoes_conferidas` | Sim |
| Cuidador profissional novo | `test_profissional_individual_ve_paciente_com_papel_conferido`, `test_profissional_de_instituicao_so_ve_paciente_atribuido_e_autorizado` | Sim |
| Convite aceito antes de concluir | `test_conta_nova_que_aceita_convite_ainda_faz_onboarding` | Sim (link) |
| Cuidador com muitos pacientes | `test_cuidador_com_varios_pacientes_tem_um_onboarding_so`, `test_profissional_com_muitos_pacientes` | Sim (11 pessoas) |
| Interromper e retomar | `test_interromper_e_retomar_na_mesma_etapa`, `test_continuar_depois_libera_app_sem_concluir` | Sim (outro aparelho) |
| Pular etapas opcionais | `test_pular_opcional_registra_como_pulada_e_avanca`, `test_familiar_sem_codigo_vai_direto_ao_fim_sem_concluir` | Sim |
| Paciente antigo configurado | `test_paciente_antigo_com_remedios_nao_ve_onboarding` | Sim |
| Conta antiga sem registro | `test_familiar_antigo_sem_registro_nao_ve_onboarding`, `test_profissional_antigo_de_instituicao_nao_ve_onboarding`, `test_conta_antiga_sem_nada_comeca_onboarding` | Sim |
| Falha do Supabase | `test_banco_fora_do_ar_nao_conclui_por_engano`, `test_salvar_com_banco_fora_nao_muda_o_estado_guardado`, `test_lista_de_acompanhados_com_banco_fora_avisa_sem_erro_tecnico`, `test_sem_arquivo_31_vale_a_tela_antiga` | Sim |
| Convite inválido e vencido | `test_convite_invalido_e_vencido_nao_avancam_nada` | Sim |
| Revogação | `test_revogacao_nao_muda_o_onboarding`, `test_familiar_revogado_some_da_lista` | Sim |
| Troca de pacientes | `test_cuidador_com_varios_pacientes_tem_um_onboarding_so` | Sim |
| Nenhuma permissão pelo perfil | `test_escolher_perfil_nao_da_permissao_a_ninguem`, `test_escolher_profissional_nao_da_acesso_institucional`, `test_familiar_nao_ganha_permissao_por_passar_pelo_onboarding` | — |
| Sem dado de saúde guardado | `test_onboarding_nao_guarda_dado_de_saude`, `test_administrador_nao_ve_pacientes_no_onboarding` | — |
