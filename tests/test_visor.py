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
