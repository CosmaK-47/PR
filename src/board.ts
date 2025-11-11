/* Copyright (c) 2021-25 MIT 6.102/6.031 course staff, all rights reserved.
 * Redistribution of original or derived work requires permission of course staff.
 */

import assert from "node:assert";
import fs from "node:fs";

export type Cell = {
    label: string | null;
    faceUp: boolean;
    controller: string | null;
};

export type State = {
    rows: number;
    cols: number;
    cells: Cell[];
    version: number;
};

type Coord = { row: number; col: number };

interface PlayerState {
    first?: Coord & { label: string };
    matchedPair?: Coord[];
    lastUnmatched?: Coord[];
}

/**
 * Memory Scramble Board ADT.
 * Mutable, concurrency-safe, implements rules 1-A..3-B.
 */
export class Board {
    private state: State;
    private watchers: Array<() => void> = [];
    private writeQueue: Promise<void> = Promise.resolve();
    private readonly playerStates = new Map<string, PlayerState>();

    public constructor(rows: number, cols: number, labels: string[]) {
        assert(rows > 0 && cols > 0);
        assert(labels.length === rows * cols);

        const cells: Cell[] = labels.map((label) => ({
            label,
            faceUp: false,
            controller: null
        }));

        this.state = { rows, cols, cells, version: 0 };
        this.checkRep();
    }

    // ── basic helpers ────────────────────────────────────────────────

    private static isValidPlayerId(id: string): boolean {
        return /^\w+$/.test(id);
    }

    private idx(r: number, c: number): number {
        return r * this.state.cols + c;
    }

    private getPlayerState(id: string): PlayerState {
        const existing = this.playerStates.get(id);
        if (existing !== undefined) return existing;
        const fresh: PlayerState = {};
        this.playerStates.set(id, fresh);
        return fresh;
    }

    private async waitForNextChange(): Promise<void> {
        const { promise, resolve } = Promise.withResolvers<void>();
        this.watchers.push(resolve);
        return promise;
    }

    private notifyWatchers(): void {
        const pending = this.watchers;
        this.watchers = [];
        for (const fn of pending) {
            fn();
        }
    }

    private boardStringFor(playerId: string): string {
        const s = this.state;
        const lines: string[] = [`${s.rows}x${s.cols}`];
        for (const c of s.cells) {
            if (c.label === null) lines.push("none");
            else if (!c.faceUp) lines.push("down");
            else if (c.controller === playerId) lines.push(`my ${c.label}`);
            else lines.push(`up ${c.label}`);
        }
        return lines.join("\n");
    }

    // ── rep invariant ────────────────────────────────────────────────

    private checkRep(): void {
        const s = this.state;
        assert(s.rows > 0 && s.cols > 0);
        assert(s.cells.length === s.rows * s.cols);

        const counts = new Map<string, number>();
        for (const cell of s.cells) {
            if (cell.label === null) {
                assert(!cell.faceUp);
                assert(cell.controller === null);
            }
            if (!cell.faceUp) {
                assert(cell.controller === null);
            }
            if (cell.controller !== null) {
                counts.set(cell.controller, (counts.get(cell.controller) ?? 0) + 1);
            }
        }
        for (const n of counts.values()) assert(n <= 2);
    }

    public get rows(): number {
        return this.state.rows;
    }

    public get cols(): number {
        return this.state.cols;
    }

    // ── core operations ──────────────────────────────────────────────

    /**
     * Flip logic implementing rules 1-A..3-B.
     */
    public async flip(playerId: string, row: number, col: number): Promise<string> {
        assert(Board.isValidPlayerId(playerId));

        if (
            !Number.isInteger(row) ||
            !Number.isInteger(col) ||
            row < 0 ||
            col < 0 ||
            row >= this.state.rows ||
            col >= this.state.cols
        ) {
            throw new Error("out of bounds");
        }

        while (true) {
            const acted = await this.withWrite(async () => {
                const s = this.state;
                const index = this.idx(row, col);
                const cell = s.cells[index];
                if (!cell) throw new Error("invalid index");

                // --- finish previous play (3-A / 3-B) ---
                const ps = this.getPlayerState(playerId);

                if (ps.matchedPair) {
                    for (const c of ps.matchedPair) {
                        const idx = this.idx(c.row, c.col);
                        const cc = s.cells[idx];
                        if (cc && cc.label !== null) {
                            cc.label = null;
                            cc.faceUp = false;
                            cc.controller = null;
                        }
                    }
                    ps.matchedPair = undefined;
                }

                if (ps.lastUnmatched) {
                    for (const c of ps.lastUnmatched) {
                        const idx = this.idx(c.row, c.col);
                        const cc = s.cells[idx];
                        if (cc && cc.label !== null && cc.faceUp && cc.controller === null) {
                            cc.faceUp = false;
                        }
                    }
                    ps.lastUnmatched = undefined;
                }

                const isSecond = ps.first !== undefined;

                if (!isSecond) {
                    // ====== FIRST CARD (rules 1-A..1-D) ======
                    if (cell.label === null) {
                        throw new Error("no card");
                    }

                    if (cell.faceUp && cell.controller !== null && cell.controller !== playerId) {
                        // 1-D: wait, do nothing now
                        return false;
                    }

                    if (!cell.faceUp) {
                        // 1-B
                        cell.faceUp = true;
                    }
                    // 1-C (face up & free) also comes here
                    cell.controller = playerId;
                    ps.first = { row, col, label: cell.label ?? "" };
                    this.playerStates.set(playerId, ps);
                } else {
                    // ====== SECOND CARD (rules 2-A..2-E) ======
                    const first = ps.first;
                    if (!first) throw new Error("internal: missing first card");
                    const firstCell = s.cells[this.idx(first.row, first.col)];

                    if (cell.label === null) {
                        // 2-A: no card there, relinquish first
                        if (firstCell) firstCell.controller = null;
                        ps.first = undefined;
                        ps.lastUnmatched = [{ row: first.row, col: first.col }];
                        this.playerStates.set(playerId, ps);
                        throw new Error("no card there");
                    }

                    if (cell.faceUp && cell.controller !== null) {
                        // 2-B: controlled, fail immediately, relinquish first
                        if (firstCell) firstCell.controller = null;
                        ps.first = undefined;
                        ps.lastUnmatched = [{ row: first.row, col: first.col }, { row, col }];
                        this.playerStates.set(playerId, ps);
                        throw new Error("card controlled");
                    }

                    // Either face down or face up but uncontrolled
                    if (!cell.faceUp) {
                        // 2-C
                        cell.faceUp = true;
                    }

                    if (cell.label === first.label) {
                        // 2-D: match, keep control of both for now
                        cell.controller = playerId;
                        if (firstCell) firstCell.controller = playerId;
                        ps.matchedPair = [
                            { row: first.row, col: first.col },
                            { row, col }
                        ];
                    } else {
                        // 2-E: mismatch, relinquish any control
                        if (firstCell && firstCell.controller === playerId) {
                            firstCell.controller = null;
                        }
                        if (cell.controller === playerId) {
                            cell.controller = null;
                        }
                        ps.lastUnmatched = [
                            { row: first.row, col: first.col },
                            { row, col }
                        ];
                    }

                    ps.first = undefined;
                    this.playerStates.set(playerId, ps);
                }

                this.state.version += 1;
                this.checkRep();
                this.notifyWatchers();
                return true;
            });

            if (acted) {
                return this.boardStringFor(playerId);
            }
            await this.waitForNextChange();
        }
    }

    /** Look at the board */
    public async look(playerId: string): Promise<string> {
        assert(Board.isValidPlayerId(playerId));
        return this.boardStringFor(playerId);
    }

    /** Map labels with a pure function, atomically. */
    public async map(
        playerId: string,
        f: (card: string) => Promise<string>
    ): Promise<string> {
        assert(Board.isValidPlayerId(playerId));
        const snapshot = this.state;
        const uniques = new Set<string>();
        for (const c of snapshot.cells) {
            if (c.label) uniques.add(c.label);
        }

        const mapping = new Map<string, string>();
        for (const v of uniques) {
            const mapped = await f(v);
            mapping.set(v, mapped);
        }

        await this.withWrite(async () => {
            const s = this.state;
            const next: State = {
                rows: s.rows,
                cols: s.cols,
                version: s.version + 1,
                cells: s.cells.map((c) => {
                    if (!c.label) return { ...c };
                    const to = mapping.get(c.label);
                    return {
                        label: to ?? c.label,
                        faceUp: c.faceUp,
                        controller: c.controller
                    };
                })
            };
            this.state = next;
            this.checkRep();
            this.notifyWatchers();
            return true;
        });

        return this.boardStringFor(playerId);
    }

    /** Watch for next observable change. */
    public async watch(playerId: string): Promise<string> {
        assert(Board.isValidPlayerId(playerId));
        await this.waitForNextChange();
        return this.boardStringFor(playerId);
    }

    /** Serialize write operations. */
    private async withWrite<T>(fn: () => Promise<T>): Promise<T> {
        const { promise, resolve, reject } = Promise.withResolvers<T>();

        const run = async (): Promise<void> => {
            try {
                const result = await fn();
                resolve(result);
            } catch (e) {
                reject(e);
            }
        };

        this.writeQueue = this.writeQueue.then(run, run);
        return promise;
    }

    // ── board file parsing ───────────────────────────────────────────

    /**
     * Make a new board by parsing a file.
     *
     * @param filename path to game board file
     * @returns a new board with the size and cards from the file
     * @throws Error if the file cannot be read or is not a valid game board
     */
    public static async parseFromFile(filename: string): Promise<Board> {
        try {
            const contents = await fs.promises.readFile(filename, "utf8");
            const lines = contents
                .split(/\r?\n/)
                .map((l) => l.trim())
                .filter((l) => l.length > 0);

            if (lines.length === 0) {
                throw new Error("empty board file");
            }

            // DON'T type as `string` directly; let TS infer string | undefined and narrow
            const header = lines[0];
            if (header === undefined) {
                throw new Error("missing header line");
            }

            const parts = header.split("x");
            if (parts.length !== 2) {
                throw new Error("invalid header line");
            }

            const rowStr = parts[0] ?? "";
            const colStr = parts[1] ?? "";
            const rows = Number.parseInt(rowStr, 10);
            const cols = Number.parseInt(colStr, 10);

            if (
                !Number.isInteger(rows) ||
                !Number.isInteger(cols) ||
                rows <= 0 ||
                cols <= 0
            ) {
                throw new Error("invalid dimensions");
            }

            const labels = lines.slice(1);
            const expected = rows * cols;
            if (labels.length !== expected) {
                throw new Error(
                    `wrong number of labels: expected ${expected}, got ${labels.length}`
                );
            }

            return new Board(rows, cols, labels);
        } catch (e) {
            const msg = e instanceof Error ? e.message : String(e);
            throw new Error(`parse error: ${msg}`);
        }
    }

}
