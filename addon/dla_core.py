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


@numba.jit(nopython=True)
def run_dla_batch(
    grid,
    width,
    height,
    num_attempts,
    stickiness,
    b_left,
    b_right,
    b_top,
    b_bottom,
):
    """Advance an existing DLA simulation by a bounded particle batch."""
    max_spawn_distance = 20
    kill_distance = 40

    for _index in range(num_attempts):
        side = random.randint(0, 3)
        if side == 0:
            particle_x = random.randint(
                b_left - max_spawn_distance, b_right + max_spawn_distance
            )
            particle_y = b_top + max_spawn_distance
        elif side == 1:
            particle_x = random.randint(
                b_left - max_spawn_distance, b_right + max_spawn_distance
            )
            particle_y = b_bottom - max_spawn_distance
        elif side == 2:
            particle_x = b_left - max_spawn_distance
            particle_y = random.randint(
                b_bottom - max_spawn_distance, b_top + max_spawn_distance
            )
        else:
            particle_x = b_right + max_spawn_distance
            particle_y = random.randint(
                b_bottom - max_spawn_distance, b_top + max_spawn_distance
            )

        while True:
            move = random.randint(0, 3)
            if move == 0:
                particle_y -= 1
            elif move == 1:
                particle_y += 1
            elif move == 2:
                particle_x -= 1
            else:
                particle_x += 1

            if (
                particle_x < b_left - kill_distance
                or particle_x > b_right + kill_distance
                or particle_y < b_bottom - kill_distance
                or particle_y > b_top + kill_distance
            ):
                break

            if (
                particle_x <= 0
                or particle_x >= width - 1
                or particle_y <= 0
                or particle_y >= height - 1
            ):
                break

            has_neighbor = (
                grid[particle_y - 1, particle_x]
                or grid[particle_y + 1, particle_x]
                or grid[particle_y, particle_x - 1]
                or grid[particle_y, particle_x + 1]
                or grid[particle_y - 1, particle_x - 1]
                or grid[particle_y - 1, particle_x + 1]
                or grid[particle_y + 1, particle_x - 1]
                or grid[particle_y + 1, particle_x + 1]
            )
            if has_neighbor and random.random() < stickiness:
                grid[particle_y, particle_x] = 1

                if particle_x < b_left:
                    b_left = particle_x
                if particle_x > b_right:
                    b_right = particle_x
                if particle_y < b_bottom:
                    b_bottom = particle_y
                if particle_y > b_top:
                    b_top = particle_y
                break

    return b_left, b_right, b_top, b_bottom


class DLAState:
    """Mutable simulation state that can be advanced without blocking Blender."""

    def __init__(self, width, height, num_particles, stickiness):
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

        center_x = width // 2
        center_y = height // 2
        self.grid[center_y, center_x] = 1
        self.b_left = center_x
        self.b_right = center_x
        self.b_top = center_y
        self.b_bottom = center_y
        self.completed_attempts = 1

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
        ) = run_dla_batch(
            self.grid,
            self.width,
            self.height,
            attempts,
            self.stickiness,
            self.b_left,
            self.b_right,
            self.b_top,
            self.b_bottom,
        )
        self.completed_attempts += attempts
        return self.done

    def result(self):
        return self.grid.astype(np.float32)


def generate_dla_grid(
    width=DEFAULT_WIDTH,
    height=DEFAULT_HEIGHT,
    num_particles=DEFAULT_NUM_PARTICLES,
    stickiness=DEFAULT_STICKINESS,
):
    """Generate a DLA grid synchronously and return a float32 array."""
    state = DLAState(width, height, num_particles, stickiness)
    while not state.advance(max(1, num_particles - state.completed_attempts)):
        pass
    return state.result()
