"""Onboarding (Fase 2): regras do roteiro, contas antigas, retomar, pular, concluir e falha do banco."""
from __future__ import annotations

from datetime import datetime

import pytest

from core import onboarding as nucleo
from core.modelos import Perfil
from core.onboarding import Estado
from services import compartilhar
from services import onboarding as servico
from services.autorizador import PADRAO
from services.contexto import VerificacaoIndisponivel, montar


# ---------- núcleo (sem banco) ----------
def test_roteiro_do_paciente_tem_as_sete_etapas_e_conclusao():
    assert nucleo.roteiro("paciente") == ["boas_vindas", "perfil", "identificacao", "tratamento", "rotina",
                                          "rede", "telegram", "conclusao"]


def test_familiar_e_profissional_nao_passam_pelo_cadastro_de_remedios():
    for perfil in ("familiar", "profissional"):
        assert "tratamento" not in nucleo.roteiro(perfil)
        assert "telegram" not in nucleo.roteiro(perfil)


def test_etapa_obrigatoria_nao_pode_ser_pulada():
    with pytest.raises(ValueError):
        nucleo.avancar(Estado(perfil="paciente", etapa_atual="identificacao"), pulou=True)


def test_pular_opcional_registra_como_pulada_e_avanca():
    e = nucleo.avancar(Estado(perfil="paciente", etapa_atual="telegram"), pulou=True)
    assert e.etapa_atual == "conclusao" and "telegram" in e.puladas and "telegram" not in e.concluidas


def test_fazer_depois_de_pular_tira_da_lista_de_puladas():
    e = Estado(perfil="paciente", etapa_atual="telegram", puladas=("telegram",))
    e = nucleo.avancar(e)
    assert "telegram" in e.concluidas and "telegram" not in e.puladas


def test_voltar_nao_passa_do_comeco():
    assert nucleo.voltar(Estado()).etapa_atual == "boas_vindas"


def test_trocar_de_perfil_reinicia_etapas_do_perfil_anterior():
    e = Estado(perfil="paciente", etapa_atual="rotina", concluidas=("boas_vindas", "perfil", "identificacao"),
               puladas=("tratamento",))
    e = nucleo.escolher_perfil(nucleo.ir_para(e, "perfil"), "familiar")
    assert e.etapa_atual == "identificacao" and e.puladas == ()
    assert "identificacao" not in e.concluidas


def test_continuar_depois_so_apos_obrigatorias():
    assert not Estado(perfil="paciente", etapa_atual="identificacao", concluidas=("boas_vindas", "perfil")
                      ).obrigatorias_feitas
    assert Estado(perfil="paciente", concluidas=("boas_vindas", "perfil", "identificacao")).obrigatorias_feitas


def test_progresso_mostra_numero_da_etapa():
    assert Estado(perfil="paciente", etapa_atual="rotina").progresso == (5, 8)


@pytest.mark.parametrize("trat,acomp,inst,perfil", [
    (True, False, False, "paciente"), (False, True, False, "familiar"), (False, False, True, "profissional"),
    (True, True, True, "paciente")])
def test_conta_antiga_conta_como_concluida(trat, acomp, inst, perfil):
    e = nucleo.legado(trat, acomp, inst)
    assert e.concluido and e.perfil == perfil and e.origem == "legado"


def test_conta_sem_nada_nao_e_legado():
    assert nucleo.legado(False, False, False) is None


# ---------- serviço (memória e banco de teste) ----------
def _percorrer_paciente(base, uid: str) -> Estado:
    e = servico.carregar(base, uid, False, False)
    e = servico.avancar(base, uid, e)                         # boas-vindas
    e = servico.escolher_perfil(base, uid, e, "paciente")
    e = servico.avancar(base, uid, e)                         # identificação
    return e


def test_paciente_novo_percorre_pula_e_conclui(amb):
    uid = amb.conta("novo")
    base = amb.repo()
    servico.iniciar(base, uid)
    e = _percorrer_paciente(base, uid)
    assert e.etapa_atual == "tratamento"
    for _ in ("tratamento", "rotina", "rede", "telegram"):
        e = servico.avancar(base, uid, e, pulou=True)
    assert e.etapa_atual == "conclusao" and not e.concluido
    e = servico.concluir(base, uid, e)
    lido = servico.carregar(base, uid, False, False)
    assert lido.concluido and lido.perfil == "paciente"
    assert set(lido.puladas) == {"tratamento", "rotina", "rede", "telegram"}
    acoes = [a["acao"] for a in amb.auditoria(uid)]
    assert "onboarding_perfil" in acoes and "onboarding_concluido" in acoes


def test_interromper_e_retomar_na_mesma_etapa(amb):
    uid = amb.conta("retoma")
    base = amb.repo()
    servico.iniciar(base, uid)
    e = servico.avancar(base, uid, _percorrer_paciente(base, uid))   # fez o tratamento
    assert e.etapa_atual == "rotina"
    # "fechou o app": nova leitura do zero
    lido = servico.carregar(amb.repo(), uid, False, False)
    assert lido.etapa_atual == "rotina" and "tratamento" in lido.concluidas and not lido.concluido


def test_nao_conclui_fora_da_tela_de_conclusao(amb):
    uid = amb.conta("cedo")
    base = amb.repo()
    e = _percorrer_paciente(base, uid)
    with pytest.raises(ValueError):
        servico.concluir(base, uid, e)
    assert not servico.carregar(base, uid, False, False).concluido


def test_continuar_depois_libera_app_sem_concluir(amb):
    uid = amb.conta("depois")
    base = amb.repo()
    e = _percorrer_paciente(base, uid)
    servico.adiar(base, uid, e)
    lido = servico.carregar(base, uid, False, False)
    assert lido.adiado and not lido.concluido and lido.etapa_atual == "tratamento"
    lido = servico.retomar(base, uid, lido)
    assert not servico.carregar(base, uid, False, False).adiado


def test_continuar_depois_antes_das_obrigatorias_e_recusado(amb):
    uid = amb.conta("cedo2")
    base = amb.repo()
    e = servico.carregar(base, uid, False, False)
    with pytest.raises(ValueError):
        servico.adiar(base, uid, e)


def test_paciente_antigo_com_remedios_nao_ve_onboarding(amb):
    uid = amb.conta("antigo", com_exemplo=True)
    perfil = Perfil.de_dict(amb.repo(uid).obter_perfil())
    e = servico.carregar(amb.repo(), uid, bool(perfil.iniciado_em), False)
    assert e.concluido and e.origem == "legado"


def test_familiar_antigo_sem_registro_nao_ve_onboarding(amb):
    pac, fam = amb.conta("pac", com_exemplo=True), amb.conta("fam")
    amb.vincular(pac, fam)
    e = servico.carregar(amb.repo(), fam, False, True)
    assert e.concluido and e.perfil == "familiar"


def test_conta_antiga_sem_nada_comeca_onboarding(amb):
    uid = amb.conta("vazia")
    e = servico.carregar(amb.repo(), uid, False, False)
    assert not e.concluido and e.etapa_atual == "boas_vindas"


def test_conta_nova_que_aceita_convite_ainda_faz_onboarding(amb):
    """Criou a conta pelo link e aceitou o convite: o registro criado na criação da conta vale, não o 'legado'."""
    pac, fam = amb.conta("pac2", com_exemplo=True), amb.conta("fam2")
    servico.iniciar(amb.repo(), fam)
    amb.vincular(pac, fam)
    e = servico.carregar(amb.repo(), fam, False, True)
    assert not e.concluido and e.etapa_atual == "boas_vindas"
    assert servico.em_andamento(amb.repo(), fam)


def test_iniciar_nao_apaga_progresso_existente(amb):
    uid = amb.conta("dupla")
    base = amb.repo()
    servico.iniciar(base, uid)
    _percorrer_paciente(base, uid)
    servico.iniciar(base, uid)
    assert servico.carregar(base, uid, False, False).etapa_atual == "tratamento"


def test_reabrir_depois_de_concluido_fica_no_historico(amb):
    uid = amb.conta("reabre")
    base = amb.repo()
    e = _percorrer_paciente(base, uid)
    for _ in range(4):
        e = servico.avancar(base, uid, e, pulou=True)
    e = servico.concluir(base, uid, e)
    e = servico.retomar(base, uid, e, "telegram")
    assert not e.concluido and e.etapa_atual == "telegram"
    assert "onboarding_reaberto" in [a["acao"] for a in amb.auditoria(uid)]


def test_escolher_perfil_nao_da_permissao_a_ninguem(amb):
    pac, prof = amb.conta("pac3", com_exemplo=True), amb.conta("prof")
    base = amb.repo()
    e = servico.avancar(base, prof, servico.carregar(base, prof, False, False))
    servico.escolher_perfil(base, prof, e, "profissional")
    assert montar(amb.repo(), prof, pac) is None       # sem convite aceito, nenhum acesso
    assert [c for c in base.listar_pacientes(prof)] == []


def test_convite_invalido_e_vencido_nao_avancam_nada(amb):
    pac, fam = amb.conta("pac4", com_exemplo=True), amb.conta("fam4")
    servico.iniciar(amb.repo(), fam)
    for codigo in ("ZZZZZZZZ", amb.convite_vencido(pac)):
        with pytest.raises(Exception):
            compartilhar.aceitar(amb.repo(), codigo, fam)
    assert montar(amb.repo(), fam, pac) is None
    assert servico.carregar(amb.repo(), fam, False, False).etapa_atual == "boas_vindas"


def test_revogacao_nao_muda_o_onboarding(amb):
    pac, fam = amb.conta("pac5", com_exemplo=True), amb.conta("fam5")
    amb.vincular(pac, fam)
    amb.definir_papel(pac, fam, "familiar", PADRAO["familiar"])
    amb.desvincular(pac, fam, pac)
    assert montar(amb.repo(), fam, pac) is None
    # conta antiga do familiar (sem registro), agora sem ninguém: volta a ver o começo, sem erro
    assert not servico.carregar(amb.repo(), fam, False, False).concluido


# ---------- falha do banco ----------
class _Quebrado:
    def obter_onboarding(self, _):
        raise ConnectionError("fora do ar")

    def salvar_onboarding(self, *_):
        raise ConnectionError("fora do ar")


class _SemTabela:
    def obter_onboarding(self, _):
        e = Exception("relation onboarding does not exist")
        e.code = "42P01"
        raise e


def test_banco_fora_do_ar_nao_conclui_por_engano():
    with pytest.raises(VerificacaoIndisponivel):
        servico.carregar(_Quebrado(), "u", True, True)
    assert servico.em_andamento(_Quebrado(), "u") is False
    servico.iniciar(_Quebrado(), "u")        # não quebra a criação da conta


def test_sem_arquivo_31_vale_a_tela_antiga():
    assert servico.carregar(_SemTabela(), "u", False, False) is None


def test_estado_concluido_marcador():
    assert nucleo.ESTADO_CONCLUIDO.concluido and nucleo.ESTADO_CONCLUIDO.concluido_em == datetime.min


# ---------- instituições e vários pacientes (banco de teste) ----------
def test_profissional_antigo_de_instituicao_nao_ve_onboarding(amb):
    if amb.tipo != "supabase":
        pytest.skip("instituições só existem no banco real")
    from tests.test_organizacoes import _clinica, _membro
    adm, org_id = _clinica(amb)
    cuid = _membro(amb, adm, org_id, "carla")
    assert servico.carregar(amb.repo(), cuid, False, False).perfil == "profissional"
    assert servico.carregar(amb.repo(), adm, False, False).concluido      # quem administra também


def test_cuidador_com_varios_pacientes_tem_um_onboarding_so(amb):
    cuid = amb.conta("cuid")
    servico.iniciar(amb.repo(), cuid)
    pacientes = [amb.conta(f"p{i}", com_exemplo=True) for i in range(4)]
    for p in pacientes:
        amb.vincular(p, cuid)
        amb.definir_papel(p, cuid, "cuidador")
    base = amb.repo()
    e = servico.avancar(base, cuid, servico.carregar(base, cuid, False, True))
    e = servico.escolher_perfil(base, cuid, e, "profissional")
    # trocar de paciente não muda o progresso, que é da conta logada
    for p in pacientes:
        assert montar(amb.repo(), cuid, p).papel == "cuidador"
        assert servico.carregar(amb.repo(), cuid, False, True).etapa_atual == "identificacao"
    # e não grava nada na conta dos pacientes
    for p in pacientes:
        assert amb.repo().obter_onboarding(p) is None


# ---------- Fase 3: familiar ----------
def _familiar_ate_codigo(base, uid: str) -> Estado:
    e = servico.avancar(base, uid, servico.carregar(base, uid, False, False))
    e = servico.escolher_perfil(base, uid, e, "familiar")
    e = servico.avancar(base, uid, e)                         # identificação
    return servico.avancar(base, uid, e)                      # objetivo: acompanhar


def test_roteiro_do_familiar():
    assert nucleo.roteiro("familiar") == ["boas_vindas", "perfil", "identificacao", "objetivo", "codigo",
                                          "permissoes", "central", "conclusao"]


def test_familiar_sem_codigo_vai_direto_ao_fim_sem_concluir(amb):
    fam = amb.conta("fsc")
    base = amb.repo()
    e = _familiar_ate_codigo(base, fam)
    assert e.etapa_atual == "codigo"
    e = servico.pular_ate(base, fam, e, "conclusao")
    assert e.etapa_atual == "conclusao" and set(e.puladas) == {"codigo", "permissoes", "central"}
    assert not servico.carregar(base, fam, False, False).concluido
    assert servico.concluir(base, fam, e).concluido


def test_pular_ate_nao_atravessa_etapa_obrigatoria():
    with pytest.raises(ValueError):
        nucleo.pular_ate(Estado(perfil="familiar", etapa_atual="identificacao"), "conclusao")
    with pytest.raises(ValueError):
        nucleo.pular_ate(Estado(perfil="familiar", etapa_atual="central"), "codigo")   # não volta


def test_familiar_novo_aceita_convite_e_ve_permissoes_conferidas(amb):
    pac, fam = amb.conta("fpac", com_exemplo=True), amb.conta("fnovo")
    amb.repo(pac).salvar_perfil(nome="Rosa")
    servico.iniciar(amb.repo(), fam)
    e = _familiar_ate_codigo(amb.repo(), fam)
    assert servico.acompanhados(amb.repo(), fam) == []
    amb.vincular(pac, fam)                                    # aceitou o código antes de concluir
    amb.definir_papel(pac, fam, "cuidador")
    pessoas = servico.acompanhados(amb.repo(), fam)
    assert [(x["nome"], x["papel"]) for x in pessoas] == [("Rosa", "cuidador")]
    assert set(pessoas[0]["permissoes"]) == set(PADRAO["cuidador"])
    assert "gerenciar_medicamentos" not in pessoas[0]["permissoes"]
    e = servico.avancar(amb.repo(), fam, e)
    assert e.etapa_atual == "permissoes" and not servico.carregar(amb.repo(), fam, False, True).concluido


def test_familiar_nao_ganha_permissao_por_passar_pelo_onboarding(amb):
    pac, fam = amb.conta("fpac2", com_exemplo=True), amb.conta("fnovo2")
    amb.vincular(pac, fam)
    amb.definir_papel(pac, fam, "cuidador", ["visualizar_consultas"])
    base = amb.repo()
    e = _familiar_ate_codigo(base, fam)
    for _ in range(3):
        e = servico.avancar(base, fam, e)
    servico.concluir(base, fam, e)
    assert servico.acompanhados(amb.repo(), fam)[0]["permissoes"] == ["visualizar_consultas"]


def test_familiar_revogado_some_da_lista(amb):
    pac, fam = amb.conta("fpac3", com_exemplo=True), amb.conta("fnovo3")
    amb.vincular(pac, fam)
    assert len(servico.acompanhados(amb.repo(), fam)) == 1
    amb.desvincular(pac, fam, pac)
    assert servico.acompanhados(amb.repo(), fam) == []


def test_familiar_que_quer_cuidar_dos_proprios_remedios(amb):
    fam = amb.conta("fvira")
    base = amb.repo()
    e = servico.avancar(base, fam, servico.carregar(base, fam, False, False))
    e = servico.escolher_perfil(base, fam, e, "familiar")
    e = servico.avancar(base, fam, e)
    e = servico.virar_paciente(base, fam, e)
    lido = servico.carregar(base, fam, False, False)
    assert lido.perfil == "paciente" and lido.etapa_atual == "tratamento"
    assert {"boas_vindas", "perfil", "identificacao"} <= set(lido.concluidas)


def test_familiar_com_varias_pessoas(amb):
    fam = amb.conta("fvarias")
    pacs = [amb.conta(f"fv{i}", com_exemplo=True) for i in range(3)]
    for p in pacs:
        amb.vincular(p, fam)
    assert {x["id"] for x in servico.acompanhados(amb.repo(), fam)} == set(pacs)


# ---------- Fase 4: profissional ----------
def _pro_ate_modo(base, uid: str) -> Estado:
    e = servico.avancar(base, uid, servico.carregar(base, uid, False, False))
    e = servico.escolher_perfil(base, uid, e, "profissional")
    return servico.avancar(base, uid, e)                      # identificação


def test_roteiro_do_profissional():
    assert nucleo.roteiro("profissional") == ["boas_vindas", "perfil", "identificacao", "modo", "codigo",
                                              "instituicao", "pacientes", "central", "conclusao"]


def test_avancar_para_conclui_atual_e_pula_o_meio():
    e = Estado(perfil="profissional", etapa_atual="codigo", concluidas=("boas_vindas", "perfil", "identificacao",
                                                                        "modo"))
    e = nucleo.avancar_para(e, "pacientes")
    assert e.etapa_atual == "pacientes" and "codigo" in e.concluidas and e.puladas == ("instituicao",)
    with pytest.raises(ValueError):
        nucleo.avancar_para(Estado(perfil="profissional", etapa_atual="perfil"), "conclusao")   # passa por obrigatória


def test_profissional_sem_codigo_termina_sem_pacientes(amb):
    uid = amb.conta("prosem")
    base = amb.repo()
    e = servico.avancar_para(base, uid, _pro_ate_modo(base, uid), "conclusao")
    assert e.etapa_atual == "conclusao" and set(e.puladas) == {"codigo", "instituicao", "pacientes", "central"}
    assert servico.concluir(base, uid, e).concluido
    assert servico.acompanhados(amb.repo(), uid) == []


def test_profissional_individual_ve_paciente_com_papel_conferido(amb):
    pac, pro = amb.conta("ppac", com_exemplo=True), amb.conta("pind")
    servico.iniciar(amb.repo(), pro)
    e = servico.avancar(amb.repo(), pro, _pro_ate_modo(amb.repo(), pro))     # modo: código de paciente
    amb.vincular(pac, pro)
    amb.definir_papel(pac, pro, "cuidador")
    e = servico.avancar_para(amb.repo(), pro, e, "pacientes")
    assert e.etapa_atual == "pacientes" and "instituicao" in e.puladas
    pessoas = servico.acompanhados(amb.repo(), pro)
    assert pessoas[0]["papel"] == "cuidador" and "gerenciar_medicamentos" not in pessoas[0]["permissoes"]


def test_escolher_profissional_nao_da_acesso_institucional(amb):
    if amb.tipo != "supabase":
        pytest.skip("instituições só existem no banco real")
    from tests.test_organizacoes import _clinica, _paciente
    adm, o = _clinica(amb)
    pac = _paciente(amb, adm, o, "ana")                     # paciente autorizou a instituição
    pro = amb.conta("pnovo")
    base = amb.repo()
    e = _pro_ate_modo(base, pro)
    servico.avancar(base, pro, e)
    assert montar(amb.repo(), pro, pac) is None             # não é membro: nada
    assert servico.acompanhados(amb.repo(), pro) == [] and servico.instituicoes(amb.repo(), pro) == []


def test_profissional_de_instituicao_so_ve_paciente_atribuido_e_autorizado(amb):
    if amb.tipo != "supabase":
        pytest.skip("instituições só existem no banco real")
    from services import organizacoes as org
    from tests.test_organizacoes import _clinica, _membro, _paciente
    adm, o = _clinica(amb)
    pro = _membro(amb, adm, o, "carla")                     # aceitou o código da instituição
    assert [(x["nome"], x["papel"]) for x in servico.instituicoes(amb.repo(), pro)] == [("Clínica", "cuidador")]
    pac = _paciente(amb, adm, o, "ana", autorizar=False)
    assert servico.acompanhados(amb.repo(), pro) == []      # nem atribuído nem autorizado
    org.atribuir(amb.repo(), adm, o, pac, membro_id=pro)
    assert servico.acompanhados(amb.repo(), pro) == []      # atribuído, mas o paciente não autorizou
    org.autorizar(amb.repo(), pac, o, org.SUGESTAO_PACIENTE)
    pessoas = servico.acompanhados(amb.repo(), pro)
    assert [x["id"] for x in pessoas] == [pac] and pessoas[0]["organizacao"] == "Clínica"
    assert "gerenciar_medicamentos" not in pessoas[0]["permissoes"]
    org.revogar(amb.repo(), pac, o)                         # paciente retira a autorização
    assert servico.acompanhados(amb.repo(), pro) == []


def test_administrador_nao_ve_pacientes_no_onboarding(amb):
    if amb.tipo != "supabase":
        pytest.skip("instituições só existem no banco real")
    from tests.test_organizacoes import _clinica, _paciente
    adm, o = _clinica(amb)
    _paciente(amb, adm, o, "ana")
    assert servico.acompanhados(amb.repo(), adm) == []       # sem dado clínico para o administrador
    assert servico.instituicoes(amb.repo(), adm)[0]["papel"] == "admin_institucional"


def test_profissional_com_muitos_pacientes(amb):
    pro = amb.conta("pmuitos")
    pacs = [amb.conta(f"pm{i}", com_exemplo=True) for i in range(6)]
    for p in pacs:
        amb.vincular(p, pro)
        amb.definir_papel(p, pro, "cuidador")
    pessoas = servico.acompanhados(amb.repo(), pro)
    assert len(pessoas) == 6 and {x["papel"] for x in pessoas} == {"cuidador"}


class _InstQuebrada:
    def listar_pacientes(self, _):
        return []

    def pacientes_institucionais(self, _):
        raise ConnectionError("fora do ar")


def test_lista_de_pacientes_com_banco_fora_nao_aparece_pela_metade():
    with pytest.raises(VerificacaoIndisponivel):
        servico.acompanhados(_InstQuebrada(), "u")


# ---------- Fase 5: falhas e integração ----------
class _ListaQuebrada:
    def listar_pacientes(self, _):
        raise ConnectionError("fora do ar")


def test_lista_de_acompanhados_com_banco_fora_avisa_sem_erro_tecnico():
    with pytest.raises(VerificacaoIndisponivel):
        servico.acompanhados(_ListaQuebrada(), "u")


def test_salvar_com_banco_fora_nao_muda_o_estado_guardado(amb):
    uid = amb.conta("queda")
    base = amb.repo()
    e = _percorrer_paciente(base, uid)

    class _SoLeitura:
        def __getattr__(self, nome):
            return getattr(base, nome)

        def salvar_onboarding(self, *_):
            raise ConnectionError("fora do ar")

    with pytest.raises(ConnectionError):
        servico.avancar(_SoLeitura(), uid, e)
    assert servico.carregar(amb.repo(), uid, False, False).etapa_atual == "tratamento"


def test_onboarding_nao_guarda_dado_de_saude(amb):
    uid = amb.conta("lgpd")
    base = amb.repo()
    e = _percorrer_paciente(base, uid)
    for _ in range(4):
        e = servico.avancar(base, uid, e, pulou=True)
    servico.concluir(base, uid, e)
    linha = amb.repo().obter_onboarding(uid)
    assert set(linha) <= {"usuario_id", "perfil", "etapa_atual", "etapas_concluidas", "etapas_puladas",
                          "concluido_em", "adiado_em", "origem", "criado_em", "atualizado_em"}
    detalhes = [a.get("detalhes") or {} for a in amb.auditoria(uid) if a["acao"].startswith("onboarding_")]
    assert detalhes and all(set(d) <= {"perfil", "puladas", "etapa", "de"} for d in detalhes)


def test_iniciado_em_so_para_quem_cuida_dos_proprios_remedios(amb):
    """Familiar e profissional nunca ganham data de início de tratamento (não viram 'paciente sem remédios')."""
    for perfil in ("familiar", "profissional"):
        uid = amb.conta(f"ini{perfil}")
        base = amb.repo()
        e = servico.avancar(base, uid, servico.carregar(base, uid, False, False))
        e = servico.escolher_perfil(base, uid, e, perfil)
        servico.avancar(base, uid, e)
        assert not amb.repo(uid).obter_perfil().get("iniciado_em")
