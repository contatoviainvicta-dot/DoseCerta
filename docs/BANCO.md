# DoseCerta — Arquivos do banco (pasta `database`)

Cada arquivo é rodado no **Supabase › SQL Editor › New query › colar › Run**.

- **Todos podem ser rodados de novo** sem perder dados (conferido em 22/12/2026: instalação do zero, de 01 a 30, e depois tudo de novo).
- **Nenhum apaga tabela ou dado.** Os arquivos só criam o que falta, trocam funções por versões novas ou acrescentam travas.
- O **25 só lê**: não cria, não altera e não apaga nada. Rode sempre por último, para conferir.

## Ordem e o que cada um faz

| Arquivo | O que faz | Observação |
|---|---|---|
| `01_schema.sql` | Tabelas principais: remédios, doses tomadas, sinais vitais | |
| `02_funcoes.sql` | Marcar/desmarcar dose e repor estoque numa operação só | |
| `03_seguranca.sql` | Liga o RLS sem políticas: a chave pública não lê nada | |
| `04_contas.sql` | Contas com e-mail e senha; cada conta com os seus dados | |
| `05_telegram.sql` | Lembretes pelo Telegram (pg_cron + pg_net) | |
| `06_prazo.sql` | Remédio com prazo ("tomar até") | |
| `07_senha.sql` | Trocar senha e "Esqueci minha senha" | |
| `08_sessoes.sql` | "Continuar conectado" por 30 dias | |
| `09_comandos.sql` | Comandos do robô: /hoje, /compras, /ajuda | |
| `10_compartilhar.sql` | Conta compartilhada (convite por código) | |
| `11_consultas.sql` | Consultas e exames, com aviso no Telegram | |
| `12_agua.sql` | Água: copos e lembrete | |
| `13_rastreio.sql` | Quem registrou cada dose e medida | |
| `14_recusas_sinais.sql` | Recusas de dose, frequência cardíaca e peso | |
| `15_alteracoes.sql` | Histórico de alterações no tratamento | |
| `16_alertas.sql` | Resumo diário de alertas no Telegram | |
| `17_sintomas.sql` | Diário de sintomas | |
| `18_calendario.sql` | Frequências (dias alternados, semanal, ciclos…) e vacinas | |
| `19_injecoes.sql` | Injeções: locais e rodízio | |
| `20_seguranca_medicamentos.sql` | Alergias, princípio ativo, bulas guardadas | |
| `21_central.sql` | **Central 3.0, fase 1.** Permissões por paciente (`permissoes_paciente`) e auditoria (`auditoria_acessos`). Os vínculos que já existiam viram "familiar". | Ver "Vínculos antigos" no `PRODUCAO.md` |
| `22_central_familiar.sql` | **Fase 2.** Convite com papel (familiar, cuidador…), cancelar convite, histórico de quem teve acesso | |
| `23_organizacoes.sql` | **Fase 4.** Instituições, membros, equipes, atribuição e autorização do paciente | Regras conferidas dentro do banco |
| `24_auditoria.sql` | **Fase 5.** Limite de tentativas de login; auditoria que não aceita alteração nem exclusão | |
| `25_verificacao.sql` | **Só leitura.** Confere tabelas, RLS, funções, travas, vínculos a revisar e o modo | Rode no fim e uma vez por mês |
| `26_teto_papeis.sql` | **Auditoria, etapa 1.** Trava: cuidador, supervisor e profissional nunca alteram a receita | Vale para gravações novas |
| `27_revisao_permissoes.sql` | **Etapa 2.** Revisão dos vínculos antigos pelo paciente | |
| `28_fechar_acesso_publico.sql` | Tira das chaves públicas (anon/authenticated) a permissão nas tabelas, inclusive nas futuras | Segunda tranca, além do RLS |
| `29_central_lote.sql` | **Etapa 3.** Central de cuidados lendo todos os pacientes numa consulta | Sem ele, a Central fica mais lenta, mas funciona |
| `30_org_historico.sql` | **Etapa 4.** Histórico de atribuições e trava contra atribuição duplicada | |
| `31_onboarding.sql` | **Onboarding.** Guarda só o progresso da configuração inicial de cada conta (perfil, etapa, o que pulou) | Sem ele, o app usa a tela de boas-vindas antiga |
| `32_plataforma.sql` | **Permissões.** Administração da plataforma e autorização para criar instituição. `org_criar` passa a recusar quem não foi autorizado | Sem ele, ninguém cria instituição pelo app (o app pergunta ao banco e, sem resposta, a resposta é não). Para voltar ao jeito antigo: `32_desfazer.sql` |
| `33_sair_instituicao.sql` | **Correção.** "Sair da instituição" só para quem é membro; administrador não "remove" quem não é de lá. Evita registro falso na atividade da instituição | Sem ele, o app funciona igual. Para voltar: `33_desfazer.sql` |

## Se rodar de novo um arquivo antigo

Alguns arquivos refazem funções que um arquivo posterior melhorou. Se rodar de novo o da esquerda, rode depois os da direita:

| Rodou de novo | Rode depois |
|---|---|
| 04 | 13, 14 |
| 05 | 09, 11, 12, 14, 18, 19 |
| 09 | 11, 12, 14, 18 |
| 10 | 21, 22 |
| 11 | 12, 18 |
| 13 | 14 |
| 14 | 18 |
| 16 | 18 |
| 01 | 19 |
| 23 | 30 |

Na dúvida, rode **todos, de 01 a 30, em ordem** e depois o 25. Isso é seguro.

## Quem pode executar as funções

Todas as funções do app ficam fechadas para as chaves públicas (`anon` e `authenticated`) e abertas só para a `service_role`, usada pelo servidor do app.

O arquivo 25 confere isso de duas formas:
- uma lista com as funções principais;
- uma busca automática em **todas** as funções do esquema `public`, menos as de extensões como o pgcrypto.

Se aparecer ATENÇÃO, o detalhe já traz o comando `revoke` a rodar.
