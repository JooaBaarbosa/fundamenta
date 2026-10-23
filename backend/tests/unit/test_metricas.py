from fundamenta.evals.metricas import recall_em_k, rr


def test_recall_em_k_conta_so_o_top_k():
    assert recall_em_k(["a", "b", "c"], {"c", "z"}, 2) == 0.0
    assert recall_em_k(["a", "b", "c"], {"c", "z"}, 3) == 0.5


def test_recall_em_k_sem_alvos_e_zero():
    assert recall_em_k(["a"], set(), 8) == 0.0


def test_rr_e_o_inverso_da_posicao_do_primeiro_alvo():
    assert rr(["x", "a"], {"a"}) == 0.5
    assert rr(["a", "b"], {"a", "b"}) == 1.0
    assert rr(["x", "y", "b", "a"], {"a", "b"}) == 1 / 3


def test_rr_sem_alvo_recuperado_e_zero():
    assert rr([], {"a"}) == 0
    assert rr(["x"], {"a"}) == 0
