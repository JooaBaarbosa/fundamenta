from fundamenta.retrieval.busca import fundir_rrf


def test_fusao_basica():
    assert fundir_rrf([[1, 2, 3], [3, 1]], limite=3) == [1, 3, 2]


def test_item_so_em_uma_lista_aparece():
    assert set(fundir_rrf([[1], [2]])) == {1, 2}


def test_empate_estavel_pela_ordem_da_primeira_lista():
    assert fundir_rrf([[1, 2], [2, 1]]) == [1, 2]
    assert fundir_rrf([[5], [7]]) == [5, 7]


def test_limite():
    assert fundir_rrf([[1, 2, 3, 4]], limite=2) == [1, 2]
