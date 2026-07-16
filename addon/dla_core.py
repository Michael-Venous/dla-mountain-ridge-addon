import random

import numpy as np


try:
    import numba

    HAVE_NUMBA = True
    NUMBA_ERROR = ""
except Exception as exc:
    HAVE_NUMBA = False
    NUMBA_ERROR = str(exc)

    class numba:
        @staticmethod
        def jit(nopython=True, **_kwargs):
            del nopython

            def decorator(func):
                return func

            return decorator


DEFAULT_WIDTH = 512
DEFAULT_HEIGHT = 512
DEFAULT_NUM_PARTICLES = 150000
DEFAULT_STICKINESS = 0.3

MAX_JUMP_DISTANCE = 16
JUMP_DIRECTION_COUNT = 256
_JUMP_ANGLES = np.linspace(
    0.0, 2.0 * np.pi, JUMP_DIRECTION_COUNT, endpoint=False, dtype=np.float64
)
JUMP_COS = np.cos(_JUMP_ANGLES)
JUMP_SIN = np.sin(_JUMP_ANGLES)

_DISTANCE_OFFSETS = [
    (offset_x, offset_y, int(np.sqrt(offset_x * offset_x + offset_y * offset_y)))
    for offset_y in range(-MAX_JUMP_DISTANCE, MAX_JUMP_DISTANCE + 1)
    for offset_x in range(-MAX_JUMP_DISTANCE, MAX_JUMP_DISTANCE + 1)
    if offset_x * offset_x + offset_y * offset_y
    <= MAX_JUMP_DISTANCE * MAX_JUMP_DISTANCE
]
DISTANCE_OFFSET_X = np.asarray(
    [item[0] for item in _DISTANCE_OFFSETS], dtype=np.int16
)
DISTANCE_OFFSET_Y = np.asarray(
    [item[1] for item in _DISTANCE_OFFSETS], dtype=np.int16
)
DISTANCE_OFFSET_VALUE = np.asarray(
    [item[2] for item in _DISTANCE_OFFSETS], dtype=np.uint8
)


@numba.jit(nopython=True)
def _seed_random(seed):
    np.random.seed(seed)


@numba.jit(nopython=True, inline="always")
def _update_distance_field(distance_field, particle_x, particle_y):
    height, width = distance_field.shape
    for offset_index in range(DISTANCE_OFFSET_X.size):
        x = particle_x + int(DISTANCE_OFFSET_X[offset_index])
        y = particle_y + int(DISTANCE_OFFSET_Y[offset_index])
        if 0 <= x < width and 0 <= y < height:
            value = DISTANCE_OFFSET_VALUE[offset_index]
            if value < distance_field[y, x]:
                distance_field[y, x] = value


@numba.jit(nopython=True, inline="always")
def _has_occupied_neighbor(grid, particle_x, particle_y):
    return (
        grid[particle_y - 1, particle_x]
        or grid[particle_y + 1, particle_x]
        or grid[particle_y, particle_x - 1]
        or grid[particle_y, particle_x + 1]
        or grid[particle_y - 1, particle_x - 1]
        or grid[particle_y - 1, particle_x + 1]
        or grid[particle_y + 1, particle_x - 1]
        or grid[particle_y + 1, particle_x + 1]
    )


@numba.jit(nopython=True, inline="always")
def _advance_walker(distance_field, particle_x, particle_y, width, height):
    cluster_distance = int(distance_field[particle_y, particle_x])
    edge_clearance = min(
        particle_x - 1,
        width - 2 - particle_x,
        particle_y - 1,
        height - 2 - particle_y,
    )
    jump_distance = min(cluster_distance - 1, edge_clearance)

    if jump_distance >= 2:
        direction = np.random.randint(0, JUMP_DIRECTION_COUNT)
        move_x = int(round(JUMP_COS[direction] * jump_distance))
        move_y = int(round(JUMP_SIN[direction] * jump_distance))
        if move_x == 0 and move_y == 0:
            move_x = 1
        return particle_x + move_x, particle_y + move_y

    # Weight cardinal steps 4:1 over diagonals. This cancels the leading
    # square-lattice anisotropy while still moving on every iteration.
    move = np.random.randint(0, 20)
    if move < 4:
        particle_y -= 1
    elif move < 8:
        particle_y += 1
    elif move < 12:
        particle_x -= 1
    elif move < 16:
        particle_x += 1
    elif move == 16:
        particle_x -= 1
        particle_y -= 1
    elif move == 17:
        particle_x += 1
        particle_y -= 1
    elif move == 18:
        particle_x -= 1
        particle_y += 1
    else:
        particle_x += 1
        particle_y += 1
    return particle_x, particle_y


@numba.jit(nopython=True)
def run_dla_batch(
    grid,
    distance_field,
    width,
    height,
    num_attempts,
    stickiness,
    b_left,
    b_right,
    b_top,
    b_bottom,
    cluster_radius,
):
    """Advance DLA using exact local walks and safe empty-space jumps."""
    spawn_distance = 20
    kill_distance = 40
    added = 0
    center_x = width // 2
    center_y = height // 2

    for _attempt in range(num_attempts):
        spawn_radius = cluster_radius + spawn_distance
        kill_radius = cluster_radius + kill_distance
        kill_radius_squared = kill_radius * kill_radius
        launch_direction = np.random.randint(0, JUMP_DIRECTION_COUNT)
        particle_x = int(
            round(center_x + JUMP_COS[launch_direction] * spawn_radius)
        )
        particle_y = int(
            round(center_y + JUMP_SIN[launch_direction] * spawn_radius)
        )

        while True:
            if (
                particle_x <= 0
                or particle_x >= width - 1
                or particle_y <= 0
                or particle_y >= height - 1
            ):
                break

            particle_x, particle_y = _advance_walker(
                distance_field, particle_x, particle_y, width, height
            )

            center_delta_x = particle_x - center_x
            center_delta_y = particle_y - center_y
            if (
                center_delta_x * center_delta_x
                + center_delta_y * center_delta_y
                > kill_radius_squared
            ):
                break

            if (
                particle_x <= 0
                or particle_x >= width - 1
                or particle_y <= 0
                or particle_y >= height - 1
            ):
                break

            if (
                grid[particle_y, particle_x] == 0
                and _has_occupied_neighbor(grid, particle_x, particle_y)
                and np.random.random() < stickiness
            ):
                grid[particle_y, particle_x] = 1
                _update_distance_field(distance_field, particle_x, particle_y)
                added += 1

                if particle_x < b_left:
                    b_left = particle_x
                if particle_x > b_right:
                    b_right = particle_x
                if particle_y < b_bottom:
                    b_bottom = particle_y
                if particle_y > b_top:
                    b_top = particle_y

                particle_radius_squared = (
                    center_delta_x * center_delta_x
                    + center_delta_y * center_delta_y
                )
                if particle_radius_squared > cluster_radius * cluster_radius:
                    cluster_radius = np.sqrt(float(particle_radius_squared))
                break

    return (
        b_left,
        b_right,
        b_top,
        b_bottom,
        cluster_radius,
        added,
    )


class DLAState:
    """Mutable simulation state that can be advanced without blocking Blender."""

    def __init__(self, width, height, num_particles, stickiness, seed=None):
        if width < 3 or height < 3:
            raise ValueError("DLA dimensions must be at least 3 by 3")
        if num_particles < 1:
            raise ValueError("Particle count must be at least 1")
        if not 0.0 <= stickiness <= 1.0:
            raise ValueError("Stickiness must be between 0 and 1")

        self.width = width
        self.height = height
        self.num_particles = num_particles
        self.stickiness = stickiness
        self.grid = np.zeros((height, width), dtype=np.uint8)
        self.distance_field = np.full(
            (height, width), MAX_JUMP_DISTANCE, dtype=np.uint8
        )

        center_x = width // 2
        center_y = height // 2
        self.grid[center_y, center_x] = 1
        _update_distance_field(self.distance_field, center_x, center_y)
        self.b_left = center_x
        self.b_right = center_x
        self.b_top = center_y
        self.b_bottom = center_y
        self.cluster_radius = 0.0
        self.completed_attempts = 1
        self.stuck_particles = 1

        self.seed = (
            random.randrange(0, 2**31)
            if seed is None
            else int(seed) % (2**31)
        )
        _seed_random(self.seed)

    @property
    def done(self):
        return self.completed_attempts >= self.num_particles

    def advance(self, batch_size):
        if batch_size < 1:
            raise ValueError("Batch size must be at least 1")
        if self.done:
            return True

        attempts = min(batch_size, self.num_particles - self.completed_attempts)
        (
            self.b_left,
            self.b_right,
            self.b_top,
            self.b_bottom,
            self.cluster_radius,
            added,
        ) = run_dla_batch(
            self.grid,
            self.distance_field,
            self.width,
            self.height,
            attempts,
            self.stickiness,
            self.b_left,
            self.b_right,
            self.b_top,
            self.b_bottom,
            self.cluster_radius,
        )
        self.completed_attempts += attempts
        self.stuck_particles += added
        return self.done

    def result(self):
        return self.grid.astype(np.float32)


def generate_dla_grid(
    width=DEFAULT_WIDTH,
    height=DEFAULT_HEIGHT,
    num_particles=DEFAULT_NUM_PARTICLES,
    stickiness=DEFAULT_STICKINESS,
    seed=None,
):
    """Generate a DLA grid synchronously and return a float32 array."""
    state = DLAState(width, height, num_particles, stickiness, seed=seed)
    while not state.advance(max(1, num_particles - state.completed_attempts)):
        pass
    return state.result()
