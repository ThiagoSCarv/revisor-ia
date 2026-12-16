import json
import sys

import pytest

from revisor_ia import visor


def test_texto_do_assistente_vira_a_linha():
    evento = {"type": "assistant", "message": {"content": [{"type": "text", "text": "Lendo o diff."}]}}
    assert visor.linhas_legiveis(evento) == ["Lendo o diff."]


def test_chamada_de_ferramenta_mostra_o_nome_e_a_entrada_resumida():
    entrada = {"file_path": "x" * 300}
    evento = {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Read", "input": entrada}]}}
    [linha] = visor.linhas_legiveis(evento)
    assert linha.startswith('▶ Read {"file_path": "xxx')
    assert len(linha) == len("▶ Read ") + visor.TAMANHO_RESUMO


def test_so_resultado_de_ferramenta_com_erro_aparece():
    erro = {"type": "tool_result", "is_error": True, "content": "arquivo não existe"}
    certo = {"type": "tool_result", "content": "conteúdo do arquivo"}
    evento = {"type": "user", "message": {"content": [erro, certo]}}
    assert visor.linhas_legiveis(evento) == ["✖ arquivo não existe"]


def test_fim_mostra_o_subtipo_os_passos_e_o_custo():
    evento = {"type": "result", "subtype": "success", "num_turns": 7, "total_cost_usd": 0.42}
    assert visor.linhas_legiveis(evento) == ["■ fim: success, 7 passos, US$ 0.42"]


def test_evento_sem_mensagem_nao_mostra_nada():
    assert visor.linhas_legiveis({"type": "system", "subtype": "init"}) == []


SCRIPT = (
    "import json, sys\n"
    "prompt = sys.stdin.read()\n"
    "print(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': prompt}]}}))\n"
    "print('linha que não é JSON')\n"
    "print(json.dumps({'type': 'result', 'subtype': 'success', 'num_turns': 2, 'total_cost_usd': 0.1,"
    " 'structured_output': {'ok': True}}))\n"
    "print('aviso no stderr', file=sys.stderr)\n"
    "sys.exit(3)\n"
)


def rodar_visor(tmp_path, *comando):
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("revise isto", encoding="utf-8")
    saida = tmp_path / "saida.json"
    codigo = visor.main(["revisor-agente-x", str(prompt), str(saida), "--", *comando], esperar=lambda _: None)
    return codigo, json.loads(saida.read_text(encoding="utf-8"))


def test_acompanhar_mostra_os_eventos_e_devolve_o_ultimo_result():
    linhas = ['{"type": "assistant", "message": {"content": [{"type": "text", "text": "oi"}]}}\n',
              "texto que não é JSON\n",
              '{"type": "result", "subtype": "success", "num_turns": 1, "total_cost_usd": 0}\n']
    mostradas = []
    resultado = visor.acompanhar(linhas, mostradas.append)
    assert resultado["subtype"] == "success"
    assert mostradas == ["oi", "texto que não é JSON", "■ fim: success, 1 passos, US$ 0"]


def test_acompanhar_ignora_linhas_em_branco():
    mostradas = []
    visor.acompanhar(["\n", "   \n"], mostradas.append)
    assert mostradas == []


def test_main_grava_o_result_e_devolve_o_codigo_do_comando(tmp_path, capsys):
    codigo, fim = rodar_visor(tmp_path, sys.executable, "-c", SCRIPT)
    assert codigo == 3 and fim["codigo"] == 3
    assert fim["resultado"]["structured_output"] == {"ok": True}
    assert "aviso no stderr" in fim["erro"]
    mostrado = capsys.readouterr().out
    assert "revise isto" in mostrado and "■ fim: success, 2 passos" in mostrado


def test_main_apaga_o_arquivo_do_prompt_depois_de_ler(tmp_path):
    rodar_visor(tmp_path, sys.executable, "-c", SCRIPT)
    assert not (tmp_path / "prompt.txt").exists()


def test_main_sem_o_comando_grava_127_sem_resultado(tmp_path):
    codigo, fim = rodar_visor(tmp_path, "comando-que-nao-existe-no-path")
    assert codigo == 127 and fim["codigo"] == 127
    assert fim["resultado"] is None and fim["erro"]


def test_main_sem_o_separador_mostra_o_uso():
    with pytest.raises(SystemExit) as saida:
        visor.main(["titulo", "prompt.txt", "saida.json", "docker"])
    assert "uso:" in str(saida.value)
