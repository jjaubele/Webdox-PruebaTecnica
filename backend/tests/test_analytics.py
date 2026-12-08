import pytest

from app.analytics.agenda import Priority, build_agenda
from app.analytics.metrics import MIN_GROUP_SIZE, Evidence, compute_metrics
from app.analytics.momentum import MAX_SCORE, MomentumLevel, level_for, momentum
from app.analytics.stats import benjamini_hochberg, fisher_exact
from app.api.filters import MeetingFilters
from app.data.models import MeetingStatus
from tests.factories import classification, view

# ---------------------------------------------------------------- estadística


@pytest.mark.parametrize(
    ("table", "expected"),
    [
        # Valores de referencia de scipy.stats.fisher_exact (bilateral).
        ((8, 2, 1, 5), 0.034965034965035),
        ((3, 1, 1, 3), 0.485714285714286),
        ((10, 0, 0, 10), 1.0825088224469e-05),
        ((1, 9, 11, 3), 0.002759456185220),
        ((5, 5, 5, 5), 1.0),
    ],
)
def test_fisher_exact_matches_reference_values(table, expected):
    assert fisher_exact(*table) == pytest.approx(expected, rel=1e-9)


def test_fisher_exact_is_symmetric_and_handles_empty_tables():
    assert fisher_exact(2, 7, 8, 2) == pytest.approx(fisher_exact(7, 2, 2, 8))
    assert fisher_exact(0, 0, 0, 0) == 1.0
    with pytest.raises(ValueError):
        fisher_exact(-1, 2, 3, 4)


def test_benjamini_hochberg_matches_r_p_adjust():
    # p.adjust(c(0.01, 0.04, 0.03, 0.005), method = "BH")
    assert benjamini_hochberg([0.01, 0.04, 0.03, 0.005]) == pytest.approx([0.02, 0.04, 0.04, 0.02])
    assert benjamini_hochberg([]) == []
    assert benjamini_hochberg([0.9, 0.95]) == pytest.approx([0.95, 0.95])


# -------------------------------------------------------------------- momentum


def test_momentum_adds_the_three_dimensions():
    best = momentum(
        classification(
            urgencia="alta", acceso_decisor="decisor_invitado", siguiente_paso="compromiso_concreto"
        )
    )
    assert best.puntaje == MAX_SCORE == 6
    assert best.nivel is MomentumLevel.ALTO
    worst = momentum(
        classification(
            urgencia="exploratoria", acceso_decisor="decisor_ausente", siguiente_paso="ninguno"
        )
    )
    assert worst.puntaje == 0
    assert worst.componentes == {"urgencia": 0, "acceso_decisor": 0, "siguiente_paso": 0}


@pytest.mark.parametrize(
    ("score", "level"),
    [(0, "bajo"), (2, "bajo"), (3, "medio"), (4, "medio"), (5, "alto"), (6, "alto")],
)
def test_momentum_levels(score, level):
    assert level_for(score) == level


# --------------------------------------------------------------------- métricas


def _population():
    """20 reuniones: con señal de compra cierran 9/10, sin señal 2/10."""
    views = []
    for i in range(10):
        views.append(view(f"R{i:03d}", 1 if i < 9 else 0, senal_de_compra=True))
    for i in range(10, 20):
        views.append(view(f"R{i:03d}", 1 if i < 12 else 0, senal_de_compra=False))
    return views


def _stat(metrics, field, value):
    breakdown = next(b for b in metrics.por_campo if b.campo == field)
    return next(s for s in breakdown.valores if s.valor == value)


def test_conversion_by_category_with_lift_and_evidence():
    metrics = compute_metrics(_population())
    assert metrics.conversion.n == 20
    assert metrics.conversion.cerradas == 11
    with_signal = _stat(metrics, "senal_de_compra", "true")
    assert with_signal.conversion.cerradas == 9
    assert with_signal.lift == pytest.approx(0.9 / 0.2)
    assert with_signal.p_valor == pytest.approx(fisher_exact(9, 1, 2, 8))
    assert with_signal.evidencia in (Evidence.SIGNIFICATIVA, Evidence.INDICIO)
    lo, hi = with_signal.conversion.ic95
    assert lo < 0.9 < hi


def test_two_valued_fields_count_as_one_test():
    metrics = compute_metrics(_population())
    yes = _stat(metrics, "senal_de_compra", "true")
    no = _stat(metrics, "senal_de_compra", "false")
    assert yes.p_valor == pytest.approx(no.p_valor)
    assert yes.q_valor == no.q_valor and yes.evidencia == no.evidencia
    # El hallazgo aparece una sola vez, por el lado que convierte más.
    signal_findings = [f for f in metrics.hallazgos if f.campo == "senal_de_compra"]
    assert [f.valor for f in signal_findings] == ["true"]


def test_small_groups_get_no_verdict():
    views = _population()
    views.append(view("R099", 1, objecion_principal="alcance_funcional"))
    metrics = compute_metrics(views)
    small = _stat(metrics, "objecion_principal", "alcance_funcional")
    assert small.conversion.n < MIN_GROUP_SIZE
    assert small.p_valor is None
    assert small.evidencia is Evidence.MUESTRA_INSUFICIENTE


def test_unknown_outcomes_and_empty_meetings_are_excluded_and_reported():
    views = _population()
    views.append(view("R100", None))
    views.append(view("R101", 0, estado=MeetingStatus.SIN_REUNION))
    views.append(view("R102", 1, classified=False))
    metrics = compute_metrics(views)
    cov = metrics.cobertura
    assert (cov.reuniones, cov.base) == (23, 20)
    assert (cov.cierre_desconocido, cov.sin_reunion, cov.sin_clasificar) == (1, 1, 1)
    text = " ".join(metrics.advertencias)
    assert "cierre ilegible" in text and "sin conversación" in text and "clasificación" in text


def test_metrics_on_an_empty_selection_do_not_crash():
    metrics = compute_metrics([])
    assert metrics.conversion.tasa is None
    assert metrics.hallazgos == []
    assert any("no alcanza" in w for w in metrics.advertencias)


def test_heatmap_and_sellers():
    views = [
        view("R001", 1, vendedor="Ana", urgencia="alta", acceso_decisor="comite"),
        view("R002", 0, vendedor="Ana", urgencia="alta", acceso_decisor="comite"),
        view("R003", 1, vendedor="Luis", urgencia="baja", acceso_decisor="decisor_presente"),
    ]
    metrics = compute_metrics(views)
    cell = next(
        c for c in metrics.urgencia_x_decisor.celdas if (c.fila, c.columna) == ("alta", "comite")
    )
    assert (cell.conversion.n, cell.conversion.cerradas) == (2, 1)
    sellers = {s.vendedor: s for s in metrics.vendedores}
    assert sellers["Ana"].conversion.tasa == 0.5
    assert sellers["Luis"].conversion.tasa == 1.0
    assert sellers["Ana"].objeciones == {"presupuesto": 2}


# ----------------------------------------------------------------------- agenda


def test_agenda_excludes_won_clients_and_prioritizes_momentum_and_signal():
    views = [
        # Cliente que ya compró en una segunda reunión: su primera reunión no va.
        view("R001", 0, cliente="Acme"),
        view("R002", 1, cliente="Acme"),
        view(
            "R003",
            0,
            urgencia="alta",
            acceso_decisor="decisor_presente",
            siguiente_paso="compromiso_concreto",
            objecion_principal="integracion",
        ),
        view(
            "R004",
            0,
            urgencia="exploratoria",
            acceso_decisor="decisor_ausente",
            siguiente_paso="seguimiento_abierto",
            senal_de_compra=True,
        ),
        view(
            "R005",
            None,
            urgencia="exploratoria",
            acceso_decisor="decisor_ausente",
            siguiente_paso="ninguno",
        ),
    ]
    agenda = build_agenda(views)
    assert [i.meeting_id for i in agenda] == ["R003", "R004", "R005"]
    top, signal, low = agenda
    assert top.prioridad is Priority.ALTA and top.objecion_resoluble
    assert any("TI" in a for a in top.acciones)
    # La señal de compra sube un nivel (bajo → medio).
    assert signal.prioridad is Priority.MEDIA
    assert any("quien decide" in a for a in signal.acciones)
    assert any("fecha concreta" in a for a in low.acciones)


# ---------------------------------------------------------------------- filtros


def test_filters_combine_with_and_and_values_with_or():
    views = [
        view("R001", 1, vendedor="Ana", urgencia="alta"),
        view("R002", 0, vendedor="Luis", urgencia="media"),
        view("R003", None, vendedor="Ana", urgencia="baja"),
        view("R004", 0, vendedor="Ana", estado=MeetingStatus.SIN_REUNION),
    ]
    ids = lambda f: [v.meeting.id for v in f.apply(views)]  # noqa: E731
    assert ids(MeetingFilters(vendedor=["Ana"])) == ["R001", "R003", "R004"]
    assert ids(MeetingFilters(urgencia=["alta", "media"])) == ["R001", "R002"]
    assert ids(MeetingFilters(vendedor=["Ana"], resultado=["desconocido"])) == ["R003"]
    # Un filtro por categoría deja fuera lo que no tiene clasificación.
    assert "R004" not in ids(MeetingFilters(vendedor=["Ana"], urgencia=["alta"]))
    assert ids(MeetingFilters(incluir_sin_reunion=False)) == ["R001", "R002", "R003"]


def test_text_search_ignores_accents_and_case():
    views = [view("R001", 1, cliente="Ópticas Mirada Clara"), view("R002", 0)]
    assert [v.meeting.id for v in MeetingFilters(q="opticas").apply(views)] == ["R001"]
