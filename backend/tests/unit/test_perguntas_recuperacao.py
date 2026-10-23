from fundamenta.evals.cli import PERGUNTAS_PADRAO
from fundamenta.evals.recuperacao import carregar_perguntas

AREAS = {
    "civil",
    "processo civil",
    "trabalho",
    "consumidor",
    "penal",
    "processo penal",
    "tributário",
    "constitucional",
    "família",
    "previdenciário",
}


def test_conjunto_de_perguntas_esta_bem_formado():
    perguntas = carregar_perguntas(PERGUNTAS_PADRAO)
    assert len(perguntas) == 60
    assert len({p.id for p in perguntas}) == 60
    assert {p.area for p in perguntas} == AREAS
    assert all(p.alvos and all("#" in a for a in p.alvos) for p in perguntas)
