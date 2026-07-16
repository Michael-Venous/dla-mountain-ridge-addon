import argparse
from pathlib import Path
import time

import numba
import numpy as np
from PIL import Image


DEFAULT_WIDTH = 2048
DEFAULT_HEIGHT = 2048
DEFAULT_NUM_PARTICLES = 5_000_000
DEFAULT_STICKINESS = 0.1
DEFAULT_FRAME_INTERVAL = 5_000
DEFAULT_OUTPUT = "dla_optimized.png"
DEFAULT_FRAMES_DIR = "dla_frames"
DEFAULT_SEED = 0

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


@numba.njit
def _seed_random(seed):
    np.random.seed(seed)


@numba.njit(inline="always")
def _update_distance_field(distance_field, particle_x, particle_y):
    height, width = distance_field.shape
    for offset_index in range(DISTANCE_OFFSET_X.size):
        x = particle_x + int(DISTANCE_OFFSET_X[offset_index])
        y = particle_y + int(DISTANCE_OFFSET_Y[offset_index])
        if 0 <= x < width and 0 <= y < height:
            value = DISTANCE_OFFSET_VALUE[offset_index]
            if value < distance_field[y, x]:
                distance_field[y, x] = value


@numba.njit(inline="always")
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


@numba.njit(inline="always")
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


@numba.njit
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


def _validate_settings(width, height, num_particles, stickiness):
    if width < 3 or height < 3:
        raise ValueError("Width and height must both be at least 3")
    if num_particles < 1:
        raise ValueError("Particle count must be at least 1")
    if not 0.0 <= stickiness <= 1.0:
        raise ValueError("Stickiness must be between 0 and 1")


def _create_state(width, height):
    grid = np.zeros((height, width), dtype=np.uint8)
    distance_field = np.full(
        (height, width), MAX_JUMP_DISTANCE, dtype=np.uint8
    )
    center_x = width // 2
    center_y = height // 2
    grid[center_y, center_x] = 1
    _update_distance_field(distance_field, center_x, center_y)
    return (
        grid,
        distance_field,
        center_x,
        center_x,
        center_y,
        center_y,
        0.0,
    )


def _warm_up_numba():
    state = _create_state(32, 32)
    _seed_random(DEFAULT_SEED)
    run_dla_batch(
        state[0],
        state[1],
        32,
        32,
        1,
        DEFAULT_STICKINESS,
        state[2],
        state[3],
        state[4],
        state[5],
        state[6],
    )


def _save_grid(grid, output_path):
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(grid * np.uint8(255)).save(output_path, compress_level=1)


def _unique_frames_directory(requested_path):
    requested_path = Path(requested_path)
    if not requested_path.exists():
        requested_path.mkdir(parents=True)
        return requested_path

    suffix = 1
    while True:
        candidate = requested_path.with_name(f"{requested_path.name}_{suffix:03d}")
        if not candidate.exists():
            candidate.mkdir(parents=True)
            return candidate
        suffix += 1


def run_optimized_dla(width, height, num_particles, stickiness, seed=DEFAULT_SEED):
    """Return a DLA grid accelerated with distance-field random-walk jumps."""
    _validate_settings(width, height, num_particles, stickiness)
    (
        grid,
        distance_field,
        b_left,
        b_right,
        b_top,
        b_bottom,
        cluster_radius,
    ) = _create_state(width, height)
    _seed_random(seed)
    run_dla_batch(
        grid,
        distance_field,
        width,
        height,
        num_particles - 1,
        stickiness,
        b_left,
        b_right,
        b_top,
        b_bottom,
        cluster_radius,
    )
    return grid


def generate_dla_sequence(
    width,
    height,
    num_particles,
    stickiness,
    frame_interval,
    frames_directory,
    seed,
):
    _validate_settings(width, height, num_particles, stickiness)
    if frame_interval < 0:
        raise ValueError("Frame interval cannot be negative")

    (
        grid,
        distance_field,
        b_left,
        b_right,
        b_top,
        b_bottom,
        cluster_radius,
    ) = _create_state(width, height)
    _seed_random(seed)
    processed_particles = 1
    stuck_particles = 1
    frame_number = 0
    compute_seconds = 0.0
    image_seconds = 0.0
    output_directory = None

    if frame_interval:
        output_directory = _unique_frames_directory(frames_directory)
        image_start = time.perf_counter()
        _save_grid(grid, output_directory / f"frame_{frame_number:06d}.png")
        image_seconds += time.perf_counter() - image_start
        frame_number += 1

    while processed_particles < num_particles:
        if frame_interval:
            next_threshold = min(
                ((processed_particles // frame_interval) + 1) * frame_interval,
                num_particles,
            )
        else:
            next_threshold = num_particles
        attempts = next_threshold - processed_particles

        compute_start = time.perf_counter()
        (
            b_left,
            b_right,
            b_top,
            b_bottom,
            cluster_radius,
            added,
        ) = run_dla_batch(
            grid,
            distance_field,
            width,
            height,
            attempts,
            stickiness,
            b_left,
            b_right,
            b_top,
            b_bottom,
            cluster_radius,
        )
        compute_seconds += time.perf_counter() - compute_start
        processed_particles += attempts
        stuck_particles += added

        if frame_interval:
            image_start = time.perf_counter()
            _save_grid(grid, output_directory / f"frame_{frame_number:06d}.png")
            image_seconds += time.perf_counter() - image_start
            frame_number += 1

    return (
        grid,
        stuck_particles,
        output_directory,
        frame_number,
        compute_seconds,
        image_seconds,
    )


def _parse_arguments():
    parser = argparse.ArgumentParser(
        description="Generate a DLA ridge map and PNG animation frames."
    )
    parser.add_argument(
        "frame_interval",
        nargs="?",
        type=int,
        default=DEFAULT_FRAME_INTERVAL,
        help=(
            "save the current stuck-particle grid after every N attempted "
            f"particles; defaults to {DEFAULT_FRAME_INTERVAL}, or use 0 to "
            "disable the sequence"
        ),
    )
    parser.add_argument("--width", type=int, default=DEFAULT_WIDTH)
    parser.add_argument("--height", type=int, default=DEFAULT_HEIGHT)
    parser.add_argument("--particles", type=int, default=DEFAULT_NUM_PARTICLES)
    parser.add_argument("--stickiness", type=float, default=DEFAULT_STICKINESS)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--output", default=DEFAULT_OUTPUT)
    parser.add_argument("--frames-dir", default=DEFAULT_FRAMES_DIR)
    return parser.parse_args()


def main():
    args = _parse_arguments()
    print("Compiling the accelerated DLA kernel...")
    compile_start = time.perf_counter()
    _warm_up_numba()
    compile_seconds = time.perf_counter() - compile_start

    print(
        f"Generating {args.particles:,} particle attempts on a "
        f"{args.width}x{args.height} grid..."
    )
    (
        grid,
        stuck_particles,
        frames_directory,
        frame_count,
        compute_seconds,
        image_seconds,
    ) = generate_dla_sequence(
        args.width,
        args.height,
        args.particles,
        args.stickiness,
        args.frame_interval,
        args.frames_dir,
        args.seed,
    )

    final_image_start = time.perf_counter()
    _save_grid(grid, args.output)
    final_image_seconds = time.perf_counter() - final_image_start

    print(f"Kernel compilation: {compile_seconds:.3f}s")
    print(f"DLA growth: {compute_seconds:.3f}s")
    print(f"Stuck particles: {stuck_particles:,}")
    print(
        f"PNG output: {image_seconds + final_image_seconds:.3f}s "
        f"({frame_count} animation frames plus final image)"
    )
    print(f"Final image: {Path(args.output).resolve()}")
    if frames_directory is not None:
        print(f"Animation frames: {frames_directory.resolve()}")


if __name__ == "__main__":
    main()
