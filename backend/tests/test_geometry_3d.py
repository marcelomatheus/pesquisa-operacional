import pytest
from fastapi.testclient import TestClient

from pivonauta.domain import Constraint, LinearProgram, Variable
from pivonauta.geometry_3d import build_geometry_3d
from pivonauta.main import app


def lp(objective=(1, 2, 3), constraints=(), bounds=None, sense="max"):
    return LinearProgram(
        "Test 3D", sense, tuple(objective),
        tuple(Constraint(tuple(a), op, rhs, id=f"r{i}") for i, (a, op, rhs) in enumerate(constraints)),
        tuple(bounds if bounds is not None else (Variable("x1"), Variable("x2"), Variable("x3"))),
    )


def check_faces(data):
    for face in data.faces:
        assert len(face["indices"]) >= 3
        assert all(0 <= index < len(data.vertices) for index in face["indices"])
        assert len(set(face["indices"])) == len(face["indices"])


def test_tetrahedron_bounded_complete_faces_and_optimum():
    result = build_geometry_3d(lp(constraints=[([1, 1, 1], "le", 10)]))
    assert result.status == "feasible", result.message
    assert result.bounded is True
    assert result.dimension == 3
    assert result.region_type == "polyhedron"
    assert result.clipped is False
    assert len(result.vertices) == 4
    assert len(result.faces) == 4
    assert len(result.edges) == 6
    assert result.optimal_point == pytest.approx([0, 0, 10])
    assert result.optimal_value == pytest.approx(30)
    check_faces(result)


def test_cube_has_six_faces_and_eight_vertices():
    bounds = tuple(Variable(f"x{i}", upper_bound=2) for i in (1, 2, 3))
    result = build_geometry_3d(lp(bounds=bounds))
    assert result.status == "feasible"
    assert result.dimension == 3
    assert result.bounded
    assert len(result.vertices) == 8
    assert len(result.faces) == 6
    assert len(result.edges) == 12
    assert len(result.true_vertices) == 8


def test_unbounded_positive_orthant_marked_as_clipped():
    result = build_geometry_3d(lp(objective=(0, 0, 0)))
    assert result.status == "feasible", result.message
    assert result.bounded is False
    assert result.clipped is True
    assert result.region_type == "unbounded"
    assert len(result.vertices) == 8
    assert any(face["viewport"] for face in result.faces)
    assert result.optimal_point is not None


def test_unbounded_negative_and_positive_axes_with_free_variables():
    bounds = tuple(Variable(f"x{i}", lower_bound=None) for i in (1, 2, 3))
    result = build_geometry_3d(lp(objective=(0, 0, 0), bounds=bounds))
    assert result.status == "feasible", result.message
    assert result.bounded is False
    assert result.dimension == 3
    assert len(result.vertices) == 8


def test_infeasible_model_returns_empty_not_fake_mesh():
    result = build_geometry_3d(lp(constraints=[
        ([1, 0, 0], "le", 1), ([1, 0, 0], "ge", 2)]))
    assert result.status == "infeasible"
    assert result.vertices == []
    assert result.faces == []


def test_equality_yields_flat_feasible_polygon():
    result = build_geometry_3d(lp(
        objective=(1, 1, 1),
        constraints=[([1, 1, 1], "eq", 3)]))
    assert result.status == "feasible", result.message
    assert result.dimension == 2
    assert result.region_type == "polygon"
    assert len(result.vertices) == 3
    check_faces(result)


def test_point_and_line_degenerate_cases():
    point = build_geometry_3d(lp(bounds=tuple(
        Variable(f"x{i}", lower_bound=i, upper_bound=i) for i in (1, 2, 3))))
    assert point.status == "feasible", point.message
    assert point.dimension == 0
    assert len(point.vertices) >= 1
    segment = build_geometry_3d(lp(bounds=(
        Variable("x1", lower_bound=0, upper_bound=2),
        Variable("x2", lower_bound=0, upper_bound=0),
        Variable("x3", lower_bound=0, upper_bound=0),
    )))
    assert segment.status == "feasible", segment.message
    assert segment.dimension == 1
    assert segment.region_type == "segment"


def test_reject_non_three_variable_domain():
    with pytest.raises(ValueError):
        build_geometry_3d(LinearProgram(
            "2D", "max", (1., 2.), (),
            (Variable("x1"), Variable("x2")),
        ))


def test_http_api_and_2d_contract_remain_separate():
    client = TestClient(app)
    model = {
        "name": "3D", "sense": "max", "objective": [1, 2, 3],
        "variables": [{"id": f"x{i}"} for i in (1, 2, 3)],
        "constraints": [{"id": "r1", "coefficients": [1, 1, 1],
                         "operator": "le", "rhs": 10}],
    }
    response = client.post("/api/v1/geometry/3d", json={"model": model})
    assert response.status_code == 200, response.text
    assert response.json()["dimension"] == 3
    old_response = client.post("/api/v1/geometry", json={"model": model})
    assert old_response.status_code == 422
