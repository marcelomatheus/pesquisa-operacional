"""Three-dimensional polyhedral geometry for linear programs (standard library only).

This is a *display* algorithm, not an optimization oracle. True boundedness
and objective status come from the independently implemented Simplex. All
drawn faces are clipped to a finite viewport; clipping planes are explicitly
identified and never presented as original problem constraints.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from itertools import combinations
from math import atan2, isfinite, sqrt
from time import monotonic

from .domain import InvalidModel, LinearProgram, Variable
from .simplex import solve_simplex

Vec3 = tuple[float, float, float]
Plane = tuple[Vec3, float, str, bool]
EPS = 1e-9
MAX_INTERSECTIONS = 140_000


@dataclass(slots=True)
class Geometry3DResult:
    status: str
    region_type: str
    bounded: bool | None
    dimension: int | None
    viewport: dict[str, float]
    vertices: list[list[float]]
    true_vertices: list[list[float]]
    faces: list[dict]
    edges: list[list[int]]
    constraints: list[dict]
    optimal_point: list[float] | None
    optimal_value: float | None
    clipped: bool
    message: str

    def to_dict(self) -> dict:
        return asdict(self)


def _dot(a: Vec3, b: Vec3) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def _cross(a: Vec3, b: Vec3) -> Vec3:
    return (a[1]*b[2] - a[2]*b[1],
            a[2]*b[0] - a[0]*b[2],
            a[0]*b[1] - a[1]*b[0])


def _norm(v: Vec3) -> float:
    return sqrt(_dot(v, v))


def _unit(v: Vec3) -> Vec3:
    magnitude = _norm(v)
    if magnitude < 1e-14:
        raise ValueError("Degenerate direction")
    return tuple(x / magnitude for x in v)


def _dist(a: Vec3, b: Vec3) -> float:
    return _norm(tuple(x - y for x, y in zip(a, b, strict=True)))


def _normalize_plane(a: Vec3, rhs: float, ident: str, synthetic: bool = False) -> Plane | None:
    length = _norm(a)
    if length < 1e-14:
        if rhs < -EPS:
            raise InvalidModel("Contradictory zero-normal constraint")
        return None
    return tuple(x / length for x in a), rhs / length, ident, synthetic


def _planes(model: LinearProgram) -> tuple[list[Plane], list[dict]]:
    planes: list[Plane] = []
    descriptors: list[dict] = []
    for i, constraint in enumerate(model.constraints):
        a = tuple(constraint.coefficients)
        ident = constraint.id or f"r{i+1}"
        descriptors.append({"id": ident, "coefficients": list(a),
                            "operator": constraint.operator, "rhs": constraint.rhs,
                            "origin": "constraint"})
        if constraint.operator in ("le", "eq"):
            plane = _normalize_plane(a, constraint.rhs, ident)
            if plane is not None:
                planes.append(plane)
        if constraint.operator in ("ge", "eq"):
            plane = _normalize_plane(tuple(-v for v in a), -constraint.rhs, ident)
            if plane is not None:
                planes.append(plane)
    for i, var in enumerate(model.variables):
        basis = tuple(1.0 if i == j else 0.0 for j in range(3))
        if var.lower_bound is not None:
            ident = f"lower_{var.id}"
            plane = _normalize_plane(tuple(-v for v in basis), -var.lower_bound, ident)
            planes.append(plane)
            descriptors.append({"id": ident, "coefficients": list(basis),
                                "operator": "ge", "rhs": var.lower_bound, "origin": "lower_bound"})
        if var.upper_bound is not None:
            ident = f"upper_{var.id}"
            planes.append(_normalize_plane(basis, var.upper_bound, ident))
            descriptors.append({"id": ident, "coefficients": list(basis),
                                "operator": "le", "rhs": var.upper_bound, "origin": "upper_bound"})
    return planes, descriptors


def _intersect(first: Plane, second: Plane, third: Plane, tolerance: float) -> Vec3 | None:
    a, b, c = first[0], second[0], third[0]
    bc, ca, ab = _cross(b, c), _cross(c, a), _cross(a, b)
    determinant = _dot(a, bc)
    # Unit normals: scale-independent angular singularity test.
    if abs(determinant) <= max(tolerance * 0.1, 1e-12):
        return None
    out = tuple((first[1] * bc[i] + second[1] * ca[i] +
                 third[1] * ab[i]) / determinant for i in range(3))
    return out if all(isfinite(v) for v in out) else None


def _inside(point: Vec3, planes: list[Plane], tolerance: float) -> bool:
    return all(_dot(normal, point) <= rhs +
               tolerance * (1 + abs(rhs) + _norm(point))
               for normal, rhs, _, _ in planes)


def _unique(points: list[Vec3], tolerance: float) -> list[Vec3]:
    unique: list[Vec3] = []
    for point in points:
        if not any(_dist(point, previous) <= tolerance * 3 *
                   (1 + max(_norm(point), _norm(previous))) for previous in unique):
            unique.append(point)
    return unique


def _rank(points: list[Vec3], tolerance: float) -> int | None:
    if not points:
        return None
    origin = points[0]
    span: list[Vec3] = []
    scale = 1 + max(_norm(p) for p in points)
    for point in points[1:]:
        vector = tuple(v - o for v, o in zip(point, origin, strict=True))
        for axis in span:
            dot = _dot(vector, axis)
            vector = tuple(v - dot * u for v, u in zip(vector, axis, strict=True))
        length = _norm(vector)
        if length > tolerance * 10 * scale:
            span.append(tuple(v / length for v in vector))
            if len(span) == 3:
                break
    return len(span)


def _face_vertices(indices: list[int], vertices: list[Vec3], normal: Vec3) -> list[int]:
    """Order boundary points counterclockwise on a plane and remove collinear points."""
    if len(indices) < 3:
        return []
    centre = tuple(sum(vertices[index][axis] for index in indices) / len(indices) for axis in range(3))
    direction = min((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0),
                    key=lambda axis: abs(_dot(axis, normal)))
    u = _unit(_cross(normal, direction))
    v = _cross(normal, u)
    ordered = sorted(indices, key=lambda index: atan2(
        _dot(tuple(vertices[index][j] - centre[j] for j in range(3)), v),
        _dot(tuple(vertices[index][j] - centre[j] for j in range(3)), u)))
    # Monotone chain in the plane: avoid triangles with collinear boundary points.
    projected = {i: (_dot(vertices[i], u), _dot(vertices[i], v)) for i in indices}
    def turn(i: int, j: int, k: int) -> float:
        a, b, c = projected[i], projected[j], projected[k]
        return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])
    sorted_indices = sorted(indices, key=lambda i: projected[i])
    def chain(items: list[int]) -> list[int]:
        result: list[int] = []
        for i in items:
            while len(result) > 1 and turn(result[-2], result[-1], i) <= 1e-10:
                result.pop()
            result.append(i)
        return result
    hull = chain(sorted_indices)[:-1] + chain(sorted_indices[::-1])[:-1]
    if len(hull) < 3:
        return []
    a, b, c = (vertices[hull[j]] for j in (0, 1, 2))
    if _dot(_cross(tuple(b[k]-a[k] for k in range(3)),
                   tuple(c[k]-a[k] for k in range(3))), normal) < 0:
        hull.reverse()
    return hull


def _mesh(vertices: list[Vec3], planes: list[Plane], tolerance: float) -> tuple[list[dict], list[list[int]]]:
    faces: list[dict] = []
    seen: set[frozenset[int]] = set()
    edges: set[tuple[int, int]] = set()
    for normal, rhs, ident, artificial in planes:
        touching = [i for i, p in enumerate(vertices) if
                    abs(_dot(normal, p) - rhs) <= tolerance * 5 *
                    (1 + abs(rhs) + _norm(p))]
        if len(touching) < 3:
            continue
        ordered = _face_vertices(touching, vertices, normal)
        key = frozenset(ordered)
        if len(ordered) < 3 or key in seen:
            continue
        seen.add(key)
        faces.append({"id": ident, "indices": ordered,
                      "normal": list(normal), "viewport": artificial})
        for i in range(len(ordered)):
            left, right = ordered[i], ordered[(i + 1) % len(ordered)]
            edges.add(tuple(sorted((left, right))))
    if not faces and len(vertices) >= 2:
        # A lower-dimensional feasible set can be a segment with no 2D faces.
        for i, j in combinations(range(len(vertices)), 2):
            if _rank([vertices[i], vertices[j]], tolerance) == 1:
                edges.add(tuple(sorted((i, j))))
    return faces, [list(edge) for edge in sorted(edges)]


def _bounds(model: LinearProgram, remaining, tol: float) -> tuple[list[float | None], list[float | None], bool | None, str | None]:
    lowers: list[float | None] = []
    uppers: list[float | None] = []
    bounded = True
    for i in range(3):
        for sense, results in (("min", lowers), ("max", uppers)):
            coeff = tuple(1.0 if i == j else 0.0 for j in range(3))
            probe = LinearProgram(model.name, sense, coeff, model.constraints, model.variables)
            solved = solve_simplex(probe, tolerance=tol, include_trace=False, time_limit=remaining())
            if solved.status == "unbounded":
                results.append(None)
                bounded = False
            elif solved.status == "optimal" and solved.objective_value is not None:
                results.append(solved.objective_value)
            else:
                return lowers, uppers, None, f"Coordinate optimization ended with {solved.status}"
    return lowers, uppers, bounded, None


def build_geometry_3d(model: LinearProgram, *, tolerance: float = 1e-8,
                      time_limit: float = 10.0) -> Geometry3DResult:
    if len(model.variables) != 3:
        raise InvalidModel("Three-dimensional geometry requires exactly three variables")
    started = monotonic()
    def remaining() -> float:
        return max(0.001, time_limit - (monotonic() - started))
    zero_view = {f"{axis}_{side}": float(value)
                 for axis in "xyz" for side, value in (("min", 0), ("max", 10))}
    def empty(status: str, message: str):
        return Geometry3DResult(status, "unknown" if status != "infeasible" else "empty",
                                None, None, zero_view, [], [], [], [], [], None, None, False, message)
    relaxed = LinearProgram(model.name, "max", (0., 0., 0.), model.constraints,
                            tuple(Variable(v.id, "continuous", v.lower_bound, v.upper_bound)
                                  for v in model.variables))
    feasible = solve_simplex(relaxed, tolerance=tolerance, include_trace=False, time_limit=remaining())
    if feasible.status == "infeasible":
        return empty("infeasible", "The feasible region is empty")
    if feasible.status != "optimal" or not feasible.variables:
        return empty("not_certified", f"Feasibility ended with {feasible.status}")
    planes, descriptors = _planes(model)
    lower, upper, bounded, reason = _bounds(relaxed, remaining, tolerance)
    if bounded is None or remaining() <= 0.001:
        return empty("not_certified", reason or "Geometric computation time limit reached")
    optimum = solve_simplex(relaxed if all(abs(c) <= EPS for c in model.objective)
                            else model, tolerance=tolerance, include_trace=False, time_limit=remaining())
    opt_pt = ([optimum.variables[v.id] for v in model.variables]
              if optimum.status == "optimal" and optimum.variables else None)
    finite = [abs(value) for value in (*lower, *upper, *[feasible.variables[v.id] for v in model.variables])
              if value is not None]
    if opt_pt:
        finite += list(map(abs, opt_pt))
    radius = max(5.0, *(finite or [5.0])) * 1.35 + 1.0
    # A box is an honest rendering window, never the mathematical feasible region.
    mins = [lo if lo is not None else -radius for lo in lower]
    maxs = [hi if hi is not None else radius for hi in upper]
    for i in range(3):
        if maxs[i] - mins[i] <= tolerance:
            # Give zero-width dimensions a visible mathematical plane.
            mins[i] -= max(1.0, radius * 0.03)
            maxs[i] += max(1.0, radius * 0.03)
    viewport = dict(zip(("x_min", "y_min", "z_min", "x_max", "y_max", "z_max"), mins + maxs))
    box: list[Plane] = []
    for i, axis in enumerate("xyz"):
        basis = tuple(1.0 if j == i else 0.0 for j in range(3))
        box.append((tuple(-v for v in basis), -mins[i], f"viewport_{axis}_min", True))
        box.append((basis, maxs[i], f"viewport_{axis}_max", True))
    display_planes = planes + box
    count = len(display_planes) * (len(display_planes)-1) * (len(display_planes)-2) // 6
    if count > MAX_INTERSECTIONS:
        return empty("not_certified", "Too many plane intersections to render safely")
    points: list[Vec3] = []
    for a, b, c in combinations(display_planes, 3):
        if monotonic() - started > time_limit:
            return empty("not_certified", "Geometric computation time limit reached")
        candidate = _intersect(a, b, c, tolerance)
        if candidate is not None and _inside(candidate, display_planes, tolerance):
            points.append(candidate)
    vertices = _unique(points, tolerance)
    if not vertices:
        return empty("not_certified", "Could not construct the clipped feasible set")
    # Real vertices are intersections of original boundary planes, never box cuts.
    true_vertices = _unique([p for p in vertices if sum(
        abs(_dot(normal, p) - rhs) <= tolerance * 5 * (1 + abs(rhs) + _norm(p))
        for normal, rhs, _, _ in planes) >= 3], tolerance)
    dimension = _rank(vertices, tolerance)
    faces, edges = _mesh(vertices, display_planes, tolerance)
    clipped = not bounded
    region_type = "unbounded" if clipped else {0: "point", 1: "segment", 2: "polygon", 3: "polyhedron"}.get(dimension, "unknown")
    return Geometry3DResult("feasible", region_type, bounded, dimension, viewport,
                            [list(p) for p in vertices], [list(p) for p in true_vertices],
                            faces, edges, descriptors, opt_pt, optimum.objective_value,
                            clipped, "The displayed mesh is viewport-clipped" if clipped else "Bounded feasible region")
