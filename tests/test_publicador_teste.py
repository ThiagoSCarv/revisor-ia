import html
import json
import struct
import zipfile

import pytest
from conftest import FakeJira, config_teste, contexto, textos_dos_comentarios

from revisor_ia import publicador_teste
from revisor_ia.constantes import ResultadoTeste
from revisor_ia.jira import ErroJira, adf_para_texto
from revisor_ia.preparar_banco import MSG_BANCO_NAO_DEVOLVIDO
from revisor_ia.publicador import ComentarioPublico, comentario_aviso
from revisor_ia.publicador_teste import (
    LIMITE_ANEXO_BYTES,
    anexar_evidencias,
    evidencias_publicaveis,
    nome_da_evidencia,
    publicar_teste_usuario,
    separar_evidencias,
)

SENHA_COM_ESCAPE = 'sé"nh\\a&1'


def test_senha_com_aspas_e_barra_dentro_do_trace_json_so_avisa(tmp_path):
    trace = tmp_path / "trace.zip"
    with zipfile.ZipFile(trace, "w") as arquivo:
        arquivo.writestr("trace.trace", json.dumps({"method": "fill", "params": {"value": SENHA_COM_ESCAPE}}))
        arquivo.writestr("report.html", f"<span>{html.escape(SENHA_COM_ESCAPE)}</span>")
    jira = FakeJira()
    assert publicar_teste_usuario(jira, config_teste(qa_persona_senha=SENHA_COM_ESCAPE), contexto(), RELATORIO,
                                  comentario_qa(), [trace], False, completo=True, aviso_banco=None,
                                  pasta=tmp_path) == ResultadoTeste.CREDENCIAL
    assert jira.anexos == []


def _arquivo(tmp_path, nome, tamanho=10):
    caminho = tmp_path / nome
    caminho.write_bytes(b"x" * tamanho)
    return caminho


def test_anexar_evidencias_anexa_com_o_tipo_certo(tmp_path):
    jira = FakeJira()
    caminhos = [_arquivo(tmp_path, "a.PNG"), _arquivo(tmp_path, "b.jpg"), _arquivo(tmp_path, "c.webm"),
                _arquivo(tmp_path, "d.zip"), _arquivo(tmp_path, "e.md")]
    assert anexar_evidencias(jira, "PROJ-1", caminhos, pasta=tmp_path) == []
    assert jira.anexos == [("PROJ-1", "a.PNG", "image/png", 10), ("PROJ-1", "b.jpg", "image/jpeg", 10),
                           ("PROJ-1", "c.webm", "video/webm", 10), ("PROJ-1", "d.zip", "application/zip", 10),
                           ("PROJ-1", "e.md", "text/markdown; charset=utf-8", 10)]


def test_evidencia_grande_nao_anexa_e_volta_na_lista(tmp_path):
    jira = FakeJira()
    grande = _arquivo(tmp_path, "video.webm", LIMITE_ANEXO_BYTES + 1)
    assert anexar_evidencias(jira, "PROJ-1", [grande], pasta=tmp_path) == ["video.webm"]
    assert jira.anexos == []


def test_sufixo_desconhecido_nao_anexa(tmp_path):
    jira = FakeJira()
    assert anexar_evidencias(jira, "PROJ-1", [_arquivo(tmp_path, "x.exe")], pasta=tmp_path) == ["x.exe"]
    assert jira.anexos == []


def test_separar_evidencias_divide_anexaveis_e_recusados(tmp_path):
    ok = _arquivo(tmp_path, "a.png")
    limite = _arquivo(tmp_path, "b.zip", LIMITE_ANEXO_BYTES)
    grande = _arquivo(tmp_path, "c.webm", LIMITE_ANEXO_BYTES + 1)
    exe = _arquivo(tmp_path, "d.exe")
    assert separar_evidencias([ok, limite, grande, exe], pasta=tmp_path) == ([ok, limite], ["c.webm", "d.exe"])


class _JiraQueRecusaArquivos(FakeJira):
    def __init__(self, *recusados, status=413):
        super().__init__()
        self.recusados = set(recusados)
        self.status = status

    def anexar_arquivo(self, chave, nome, dados, tipo):
        if nome in self.recusados:
            raise ErroJira(self.status, "anexo recusado")
        return super().anexar_arquivo(chave, nome, dados, tipo)


def test_evidencia_recusada_pelo_jira_volta_na_lista_e_as_outras_seguem(tmp_path):
    jira = _JiraQueRecusaArquivos("a.png")
    assert anexar_evidencias(jira, "PROJ-1", [_arquivo(tmp_path, "a.png"), _arquivo(tmp_path, "b.png")], pasta=tmp_path) == ["a.png"]
    assert jira.anexos == [("PROJ-1", "b.png", "image/png", 10)]


def test_jira_fora_do_ar_ao_anexar_evidencia_ainda_sobe(tmp_path):
    jira = _JiraQueRecusaArquivos("a.png", status=503)
    with pytest.raises(ErroJira):
        anexar_evidencias(jira, "PROJ-1", [_arquivo(tmp_path, "a.png")], pasta=tmp_path)


def test_evidencia_ausente_nao_derruba_a_separacao(tmp_path):
    ok = _arquivo(tmp_path, "a.png")
    assert separar_evidencias([tmp_path / "sumiu.png", ok], pasta=tmp_path) == ([ok], ["sumiu.png"])


def test_evidencia_ilegivel_na_leitura_volta_na_lista_e_segue(tmp_path):
    jira = FakeJira()
    ilegivel = tmp_path / "pasta.png"
    ilegivel.mkdir()
    ok = _arquivo(tmp_path, "b.png")
    assert anexar_evidencias(jira, "PROJ-1", [ilegivel, tmp_path / "sumiu.zip", ok], pasta=tmp_path) == ["sumiu.zip", "pasta.png"]
    assert jira.anexos == [("PROJ-1", "b.png", "image/png", 10)]


# ---------- publicar_teste_usuario ----------

RELATORIO = "# Teste de usuário — PROJ-1\n\nTudo certo.\n"


def comentario_qa(texto="Teste de usuário: aprovado."):
    return comentario_aviso(False, texto)


def config_qa(**campos):
    return config_teste(qa_persona_senha="persona-123", qa_admin_senha="admin-456", banco_senha="banco-789",
                        banco_leitura_senha="leitura-000", **campos)


def test_token_do_settings_no_relatorio_descarta_a_publicacao(tmp_path):
    jira = FakeJira()
    resultado = publicar_teste_usuario(jira, config_qa(), contexto(), "o token é maven-segredo-1", comentario_qa(),
                                       [], False, completo=True, aviso_banco=None, pasta=tmp_path)
    assert resultado == ResultadoTeste.CREDENCIAL and jira.anexos == []
    assert "senha do servidor 1 do settings.xml" in textos_dos_comentarios(jira)[0]


def test_sem_settings_legivel_so_avisa_e_nao_anexa(tmp_path):
    jira = FakeJira()
    config = config_qa(maven_settings=str(tmp_path / "sumiu.xml"))
    resultado = publicar_teste_usuario(jira, config, contexto(), RELATORIO, comentario_qa(), [], False,
                                       completo=True, aviso_banco="o banco não voltou", pasta=tmp_path)
    assert resultado == ResultadoTeste.CREDENCIAL and jira.anexos == []
    (texto,) = textos_dos_comentarios(jira)
    assert "settings.xml" in texto and "o banco não voltou" in texto


def test_teste_aprovado_anexa_relatorio_e_evidencias_e_comenta(tmp_path):
    jira = FakeJira()
    print_ = _arquivo(tmp_path, "falhou.png")
    resultado = publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), [print_], False,
                                       completo=True, aviso_banco=None, pasta=tmp_path)
    assert resultado == ResultadoTeste.TESTE_OK
    assert jira.anexos == [("PROJ-1", "falhou.png", "image/png", 10), ("PROJ-1", "relatorio-qa-PROJ-1.md", RELATORIO)]
    assert jira.eventos == ["anexo", "anexo", "comentario"]
    assert "Teste de usuário: aprovado." in textos_dos_comentarios(jira)[0]
    assert jira.transicionados == []


def test_evidencia_recusada_pelo_jira_nao_derruba_a_publicacao_e_vai_no_comentario(tmp_path):
    jira = _JiraQueRecusaArquivos("a.png", "c.webm")
    evidencias = [_arquivo(tmp_path, "a.png"), _arquivo(tmp_path, "b.png"), _arquivo(tmp_path, "c.webm")]
    resultado = publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), evidencias, False,
                                       completo=True, aviso_banco=None, pasta=tmp_path)
    assert resultado == ResultadoTeste.TESTE_OK
    assert [anexo[1] for anexo in jira.anexos] == ["b.png", "relatorio-qa-PROJ-1.md"]
    [texto] = textos_dos_comentarios(jira)
    assert "Teste de usuário: aprovado." in texto
    assert texto.index("aprovado") < texto.index("a.png, c.webm")
    assert "b.png" not in texto


def test_senha_no_nome_da_evidencia_so_avisa(tmp_path):
    jira = FakeJira()
    assert publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(),
                                  [_arquivo(tmp_path, "persona-123.png")], False, completo=True,
                                  aviso_banco=None, pasta=tmp_path) == ResultadoTeste.CREDENCIAL
    assert jira.anexos == []


def test_sem_evidencia_recusada_o_comentario_vai_como_veio(tmp_path):
    jira = FakeJira()
    publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), [], False, completo=True,
                           aviso_banco=None, pasta=tmp_path)
    assert textos_dos_comentarios(jira) == [adf_para_texto(comentario_qa())]


def test_evidencias_de_pastas_diferentes_com_o_mesmo_nome_nao_colidem(tmp_path):
    (tmp_path / "admin").mkdir()
    (tmp_path / "permissoes").mkdir()
    evidencias = [_arquivo(tmp_path / "admin", "x.png"), _arquivo(tmp_path / "permissoes", "x.png")]
    jira = FakeJira()
    publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), evidencias, False,
                           completo=True, aviso_banco=None, pasta=tmp_path)
    assert [anexo[1] for anexo in jira.anexos] == ["admin__x.png", "permissoes__x.png", "relatorio-qa-PROJ-1.md"]


def test_evidencia_fora_da_pasta_da_rodada_nem_e_lida_nem_anexada(tmp_path):
    rodada = tmp_path / "rodada"
    rodada.mkdir()
    fora = tmp_path / "segredo.md"
    fora.write_text("digitou persona-123", encoding="utf-8")
    ok = _arquivo(rodada, "a.png")
    jira = FakeJira()
    assert publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(),
                                  [fora, rodada / ".." / "segredo.md", ok], False, completo=True, aviso_banco=None,
                                  pasta=rodada) == ResultadoTeste.TESTE_OK
    assert [anexo[1] for anexo in jira.anexos] == ["a.png", "relatorio-qa-PROJ-1.md"]


def test_recusadas_e_nao_anexadas_usam_o_nome_relativo_a_pasta(tmp_path):
    (tmp_path / "admin").mkdir()
    vazou = tmp_path / "admin" / "c.md"
    vazou.write_text("digitou persona-123", encoding="utf-8")
    grande = _arquivo(tmp_path / "admin", "v.webm", LIMITE_ANEXO_BYTES + 1)
    config = config_qa()
    assert evidencias_publicaveis([vazou, grande], config.credenciais(), config.credenciais_teste(),
                                  pasta=tmp_path) == ([], ["admin__v.webm", "admin__c.md"])
    jira = _JiraQueRecusaArquivos("admin__a.png")
    assert anexar_evidencias(jira, "PROJ-1", [_arquivo(tmp_path / "admin", "a.png")], pasta=tmp_path) == ["admin__a.png"]


@pytest.mark.parametrize(("relativo", "esperado"), [
    ("admin/x.png", "admin__x.png"), ("admin\\x.png", "admin__x.png"), ("./x.png", "x.png"),
    ("admin//sub/./x.png", "admin__sub__x.png"), ("admin/../permissoes/x.png", "permissoes__x.png"),
])
def test_nome_da_evidencia_troca_a_barra_por_dois_sublinhados(relativo, esperado):
    assert nome_da_evidencia(relativo) == esperado


@pytest.mark.parametrize(("devolver", "sombra"), [(True, False), (True, True), (False, False)])
def test_teste_que_reprova_publica_sem_transicionar(tmp_path, devolver, sombra):
    jira = FakeJira()
    assert publicar_teste_usuario(jira, config_qa(devolver=devolver), contexto(sombra=sombra), RELATORIO,
                                  comentario_qa(), [], True, completo=True, aviso_banco=None,
                                  pasta=tmp_path) == ResultadoTeste.TESTE_REPROVADO
    assert jira.transicionados == []
    assert len(jira.comentarios) == 1


def test_senha_da_persona_no_relatorio_so_avisa(tmp_path):
    jira = FakeJira()
    resultado = publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO + "login com persona-123\n",
                                       comentario_qa(), [_arquivo(tmp_path, "a.png")], True, completo=True, aviso_banco=None, pasta=tmp_path)
    assert resultado == ResultadoTeste.CREDENCIAL
    assert jira.anexos == [] and jira.transicionados == []
    [texto] = textos_dos_comentarios(jira)
    assert "senha da persona de teste" in texto and "persona-123" not in texto


def test_credencial_com_banco_nao_devolvido_poe_o_aviso_do_banco_no_comentario(tmp_path):
    jira = FakeJira()
    aviso = MSG_BANCO_NAO_DEVOLVIDO.format(master="206.1", atual="206.3")
    assert publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO + "persona-123", comentario_qa(), [],
                                  True, completo=True, aviso_banco=aviso, pasta=tmp_path) == ResultadoTeste.CREDENCIAL
    [texto] = textos_dos_comentarios(jira)
    assert "senha da persona de teste" in texto and "persona-123" not in texto
    assert texto.index("senha da persona de teste") < texto.index(aviso)
    assert jira.anexos == [] and jira.transicionados == []


def test_token_do_jira_no_comentario_so_avisa(tmp_path):
    jira = FakeJira()
    assert publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa("vi jira-segredo-456"),
                                  [], False, completo=True, aviso_banco=None, pasta=tmp_path) == ResultadoTeste.CREDENCIAL
    assert jira.anexos == []
    assert "jira-segredo-456" not in textos_dos_comentarios(jira)[0]


def test_senha_dentro_de_evidencia_de_texto_ou_zip_so_avisa(tmp_path):
    md = tmp_path / "passos.md"
    md.write_text("digitou admin-456", encoding="utf-8")
    trace = tmp_path / "trace.zip"
    with zipfile.ZipFile(trace, "w") as arquivo:
        arquivo.writestr("trace.trace", '{"method":"fill","params":{"value":"banco-789"}}')
    for evidencia in (md, trace):
        jira = FakeJira()
        assert publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), [evidencia],
                                      False, completo=True, aviso_banco=None, pasta=tmp_path) == ResultadoTeste.CREDENCIAL
        assert jira.anexos == []


def test_comentario_do_teste_publico_sobe(tmp_path):
    jira = FakeJira()
    jira.publico = True
    with pytest.raises(ComentarioPublico):
        publicar_teste_usuario(jira, config_qa(devolver=True), contexto(), RELATORIO, comentario_qa(), [], True, completo=True, aviso_banco=None, pasta=tmp_path)
    assert jira.transicionados == []


def _zip_com_deflate_corrompido(caminho):
    with zipfile.ZipFile(caminho, "w", zipfile.ZIP_DEFLATED) as arquivo:
        arquivo.writestr("trace.trace", "x" * 5000)
    dados = bytearray(caminho.read_bytes())
    tamanho_nome, tamanho_extra = struct.unpack("<HH", dados[26:30])
    inicio = 30 + tamanho_nome + tamanho_extra
    dados[inicio:inicio + 4] = b"\xff\xff\xff\xff"  # BTYPE=11: bloco inválido, o zlib recusa
    caminho.write_bytes(bytes(dados))
    return caminho


def test_zip_com_deflate_corrompido_nao_derruba_e_nao_vai(tmp_path):
    corrompido = _zip_com_deflate_corrompido(tmp_path / "trace.zip")
    with pytest.raises(Exception, match="invalid block type") as erro, zipfile.ZipFile(corrompido) as arquivo:
        arquivo.read("trace.trace")
    assert not isinstance(erro.value, zipfile.BadZipFile)
    ok = _arquivo(tmp_path, "a.png")
    jira = FakeJira()
    assert publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), [corrompido, ok],
                                  False, completo=True, aviso_banco=None, pasta=tmp_path) == ResultadoTeste.TESTE_OK
    assert [anexo[1] for anexo in jira.anexos] == ["a.png", "relatorio-qa-PROJ-1.md"]


def test_md_ilegivel_nao_vai_sem_ser_conferido(tmp_path):
    ilegivel = tmp_path / "passos.md"
    ilegivel.mkdir()
    jira = FakeJira()
    assert publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), [ilegivel],
                                  False, completo=True, aviso_banco=None, pasta=tmp_path) == ResultadoTeste.TESTE_OK
    assert [anexo[1] for anexo in jira.anexos] == ["relatorio-qa-PROJ-1.md"]


def test_evidencias_publicaveis_lista_as_recusadas(tmp_path):
    config = config_qa()
    ok_png = _arquivo(tmp_path, "a.png")
    ok_md = tmp_path / "b.md"
    ok_md.write_text("passos sem senha", encoding="utf-8")
    vazou = tmp_path / "c.md"
    vazou.write_text("digitou persona-123", encoding="utf-8")
    ilegivel = tmp_path / "d.md"
    ilegivel.mkdir()
    corrompido = _zip_com_deflate_corrompido(tmp_path / "e.zip")
    grande = _arquivo(tmp_path, "f.webm", LIMITE_ANEXO_BYTES + 1)
    exe = _arquivo(tmp_path, "g.exe")
    caminhos = [ok_png, ok_md, vazou, ilegivel, corrompido, grande, exe, tmp_path / "sumiu.zip"]
    publicaveis, recusadas = evidencias_publicaveis(caminhos, config.credenciais(), config.credenciais_teste(),
                                                  pasta=tmp_path)
    assert publicaveis == [ok_png, ok_md]
    assert sorted(recusadas) == ["c.md", "d.md", "e.zip", "f.webm", "g.exe", "sumiu.zip"]


def test_zip_acima_do_limite_de_anexo_nem_e_aberto(tmp_path, monkeypatch):
    grande = tmp_path / "trace.zip"
    with zipfile.ZipFile(grande, "w") as arquivo:
        arquivo.writestr("trace.trace", "x" * 100)
    aberturas = []
    original = zipfile.ZipFile

    def zip_vigiado(*args, **kwargs):
        aberturas.append(args)
        return original(*args, **kwargs)

    monkeypatch.setattr(publicador_teste, "LIMITE_ANEXO_BYTES", 10)
    monkeypatch.setattr(publicador_teste.zipfile, "ZipFile", zip_vigiado)
    assert evidencias_publicaveis([grande], {}, pasta=tmp_path) == ([], ["trace.zip"])
    jira = FakeJira()
    publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), [grande], False, completo=True, aviso_banco=None, pasta=tmp_path)
    assert aberturas == []
    assert [anexo[1] for anexo in jira.anexos] == ["relatorio-qa-PROJ-1.md"]


def _vigiar_membros_lidos(monkeypatch):
    lidos = []
    original = zipfile.ZipFile.open

    def open_vigiado(self, nome, *args, **kwargs):
        lidos.append(getattr(nome, "filename", nome))
        return original(self, nome, *args, **kwargs)

    monkeypatch.setattr(zipfile.ZipFile, "open", open_vigiado)
    return lidos


def _trace_com_print_grande(caminho, senha):
    with zipfile.ZipFile(caminho, "w") as arquivo:
        arquivo.writestr("resources/tela.png", b"\x89PNG" + b"\0" * 2_000_000)
        arquivo.writestr("resources/tela.JPEG", b"\xff\xd8" + b"\0" * 1000)
        arquivo.writestr("video.webm", b"\x1a\x45" + b"\0" * 1000)
        arquivo.writestr("trace.trace", json.dumps({"method": "fill", "params": {"value": senha}}))
    return caminho


def test_senha_no_trace_e_achada_sem_ler_print_nem_video_do_zip(tmp_path, monkeypatch):
    trace = _trace_com_print_grande(tmp_path / "trace.zip", "persona-123")
    lidos = _vigiar_membros_lidos(monkeypatch)
    config = config_qa()
    assert evidencias_publicaveis([trace], config.credenciais(), config.credenciais_teste(),
                                  pasta=tmp_path) == ([], ["trace.zip"])
    assert lidos == ["trace.trace"]
    lidos.clear()
    jira = FakeJira()
    assert publicar_teste_usuario(jira, config, contexto(), RELATORIO, comentario_qa(), [trace], False,
                                  completo=True, aviso_banco=None, pasta=tmp_path) == ResultadoTeste.CREDENCIAL
    assert lidos == ["trace.trace"]
    assert jira.anexos == []


def test_limite_do_zip_conta_tambem_os_prints(tmp_path, monkeypatch):
    trace = _trace_com_print_grande(tmp_path / "trace.zip", "sem-senha")
    lidos = _vigiar_membros_lidos(monkeypatch)
    monkeypatch.setattr(publicador_teste, "LIMITE_ZIP_DESCOMPACTADO", 1_000_000)
    assert evidencias_publicaveis([trace], {}, pasta=tmp_path) == ([], ["trace.zip"])
    assert lidos == []


def test_zip_limpo_com_print_vai_sem_o_print_ser_lido(tmp_path, monkeypatch):
    trace = _trace_com_print_grande(tmp_path / "trace.zip", "sem-senha")
    lidos = _vigiar_membros_lidos(monkeypatch)
    config = config_qa()
    assert evidencias_publicaveis([trace], config.credenciais(), config.credenciais_teste(),
                                  pasta=tmp_path) == ([trace], [])
    assert lidos == ["trace.trace"]


def test_zip_bomb_com_tamanho_declarado_menor_que_o_conteudo_nao_vai(tmp_path):
    bomba = tmp_path / "trace.zip"
    with zipfile.ZipFile(bomba, "w", zipfile.ZIP_DEFLATED) as arquivo:
        arquivo.writestr("trace.trace", "x" * 5000)
    dados = bytearray(bomba.read_bytes())
    central = dados.index(b"PK\x01\x02")
    dados[22:26] = struct.pack("<I", 10)  # file_size no cabeçalho local
    dados[central + 24:central + 28] = struct.pack("<I", 10)  # e no diretório central
    bomba.write_bytes(bytes(dados))
    with zipfile.ZipFile(bomba) as arquivo:
        assert arquivo.getinfo("trace.trace").file_size == 10
    assert evidencias_publicaveis([bomba], {}, pasta=tmp_path) == ([], ["trace.zip"])


def test_zip_com_membro_do_meio_corrompido_nao_vai(tmp_path):
    corrompido = _zip_com_deflate_corrompido(tmp_path / "trace.zip")
    with zipfile.ZipFile(corrompido, "a") as arquivo:
        arquivo.writestr("depois.trace", "sem senha")
    assert evidencias_publicaveis([corrompido], {}, pasta=tmp_path) == ([], ["trace.zip"])


def test_senha_em_uma_de_duas_evidencias_descarta_a_publicacao(tmp_path):
    limpo = tmp_path / "a.zip"
    with zipfile.ZipFile(limpo, "w") as arquivo:
        arquivo.writestr("trace.trace", '{"method":"click"}')
    vazou = tmp_path / "b.zip"
    with zipfile.ZipFile(vazou, "w") as arquivo:
        arquivo.writestr("trace.trace", '{"method":"fill","params":{"value":"admin-456"}}')
    jira = FakeJira()
    assert publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), [limpo, vazou], False,
                                  completo=True, aviso_banco=None, pasta=tmp_path) == ResultadoTeste.CREDENCIAL
    assert jira.anexos == []
    [texto] = textos_dos_comentarios(jira)
    assert "admin-456" not in texto


def test_credencial_reportada_segue_a_ordem_das_credenciais(tmp_path):
    primeira = tmp_path / "a.md"
    primeira.write_text("digitou admin-456", encoding="utf-8")
    segunda = tmp_path / "b.md"
    segunda.write_text("digitou persona-123", encoding="utf-8")
    config = config_qa()
    jira = FakeJira()
    publicar_teste_usuario(jira, config, contexto(), RELATORIO, comentario_qa(), [primeira, segunda], False,
                           completo=True, aviso_banco=None, pasta=tmp_path)
    jira_invertido = FakeJira()
    publicar_teste_usuario(jira_invertido, config, contexto(), RELATORIO, comentario_qa(), [segunda, primeira],
                           False, completo=True, aviso_banco=None, pasta=tmp_path)
    assert textos_dos_comentarios(jira) == textos_dos_comentarios(jira_invertido)


def test_teste_incompleto_sem_devolucao_nao_e_ok(tmp_path):
    jira = FakeJira()
    assert publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), [], False,
                                  completo=False, aviso_banco=None, pasta=tmp_path) == ResultadoTeste.TESTE_INCOMPLETO
    assert len(jira.comentarios) == 1 and jira.transicionados == []


def test_teste_incompleto_que_reprova_continua_reprovado(tmp_path):
    jira = FakeJira()
    assert publicar_teste_usuario(jira, config_qa(devolver=True), contexto(), RELATORIO, comentario_qa(), [], True,
                                  completo=False, aviso_banco=None, pasta=tmp_path) == ResultadoTeste.TESTE_REPROVADO


def test_completo_e_obrigatorio_e_so_por_nome(tmp_path):
    jira = FakeJira()
    with pytest.raises(TypeError):
        publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), [], False, aviso_banco=None, pasta=tmp_path)
    with pytest.raises(TypeError):
        publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), [], False, True,
                               aviso_banco=None, pasta=tmp_path)
    with pytest.raises(TypeError):
        publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), [], False, completo=True,
                               pasta=tmp_path)
    with pytest.raises(TypeError):
        publicar_teste_usuario(jira, config_qa(), contexto(), RELATORIO, comentario_qa(), [], False, completo=True,
                               aviso_banco=None)
    assert jira.anexos == [] and jira.comentarios == []
