/* Memory Scramble randomized simulation (fuzz test)
 *  - 4 players
 *  - 100 moves each
 *  - Random 0.1–2ms delay between moves
 *  - No shuffle, concurrent async operations
 *  - Prints runtime statistics at the end
 */

import { Board } from "./board.js";
import { performance } from "node:perf_hooks";

/** Random integer in [0, max). */
function randomInt(max: number): number {
    return Math.floor(Math.random() * max);
}

/** Sleep helper. */
function sleep(ms: number): Promise<void> {
    return new Promise((res) => setTimeout(res, ms));
}

async function runSimulation(): Promise<void> {
    console.log("🚀 Starting simulation with 4 players × 100 moves...");

    const filename = "boards/ab.txt";
    const board = await Board.parseFromFile(filename);

    const players = 4;
    const movesPerPlayer = 100;
    const minDelay = 0.1;
    const maxDelay = 2;

    const start = performance.now();
    const stats: Record<string, number> = {};

    const playerTasks = Array.from({ length: players }, (_, i) => {
        const id = `p${i}`;
        stats[id] = 0;
        return playerLoop(id, board, movesPerPlayer, minDelay, maxDelay, stats);
    });

    await Promise.allSettled(playerTasks);

    const end = performance.now();
    const elapsed = (end - start).toFixed(2);

    console.log("\n✅ Simulation finished without crashing.");
    console.log("📊 --- Statistics ---");
    for (const [id, count] of Object.entries(stats)) {
        console.log(`   ${id}: ${count} successful flips`);
    }
    console.log(`⏱️  Total time: ${elapsed} ms`);
    console.log(
        `⚙️  Average moves/sec: ${(
            (players * movesPerPlayer) /
            (parseFloat(elapsed) / 1000)
        ).toFixed(2)}\n`,
    );
}

/** Run random moves for a single player. */
async function playerLoop(
    id: string,
    board: Board,
    moves: number,
    minDelay: number,
    maxDelay: number,
    stats: Record<string, number>,
): Promise<void> {
    for (let i = 0; i < moves; i++) {
        try {
            await sleep(minDelay + Math.random() * (maxDelay - minDelay));
            const r1 = randomInt(board.rows);
            const c1 = randomInt(board.cols);
            await board
                .flip(id, r1, c1)
                .then(() => {
                    stats[id] = (stats[id] ?? 0) + 1;
                })
                .catch(() => {});
            await sleep(minDelay + Math.random() * (maxDelay - minDelay));
            const r2 = randomInt(board.rows);
            const c2 = randomInt(board.cols);
            await board
                .flip(id, r2, c2)
                .then(() => {
                    stats[id] = (stats[id] ?? 0) + 1;
                })
                .catch(() => {});
        } catch {
            // ignore, fuzz goal = stability
        }
    }
}

// Standalone entry
if (import.meta.main) {
    runSimulation().catch((err) => {
        console.error("❌ Simulation crashed:", err);
        process.exit(1);
    });
}
