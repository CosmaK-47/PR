import assert from 'node:assert';
import { Board } from '../src/board.js';

/** Helper: get cell description at (row,col) from BOARD_STATE string. */
function cellAt(
    state: string,
    row: number,
    col: number,
    rows: number,
    cols: number,
): string {
    const lines = state.split('\n');
    const index = 1 + row * cols + col;
    return lines[index] ?? '';
}

describe('Board basic flipping rules', () => {

    it('1-B: first flip of face-down card turns it up and controlled', async () => {
        const board = new Board(1, 1, ['A']);

        const before = await board.look('p');
        assert.strictEqual(cellAt(before, 0, 0, 1, 1), 'down');

        const after = await board.flip('p', 0, 0);
        assert.strictEqual(cellAt(after, 0, 0, 1, 1), 'my A');
    });

    it('2-E + 3-B: mismatch leaves cards up, then flips them down on next first', async () => {
        const board = new Board(1, 3, ['A', 'B', 'C']);

        // first card: B at (0,1)
        await board.flip('p', 0, 1);
        // second card: C at (0,2) -> mismatch
        await board.flip('p', 0, 2);

        let state = await board.look('p');
        assert.ok(cellAt(state, 0, 1, 1, 3).startsWith('up '));
        assert.ok(cellAt(state, 0, 2, 1, 3).startsWith('up '));

        // next first-card flip: A at (0,0) triggers 3-B
        const state2 = await board.flip('p', 0, 0);
        assert.strictEqual(cellAt(state2, 0, 1, 1, 3), 'down');
        assert.strictEqual(cellAt(state2, 0, 2, 1, 3), 'down');
        assert.ok(cellAt(state2, 0, 0, 1, 3).startsWith('my '));
    });

    it('2-D + 3-A: matched pair is removed on next first flip', async () => {
        const board = new Board(1, 2, ['A', 'A']);

        await board.flip('p', 0, 0); // first A
        await board.flip('p', 0, 1); // second A -> match

        let state = await board.look('p');
        assert.strictEqual(cellAt(state, 0, 0, 1, 2), 'my A');
        assert.strictEqual(cellAt(state, 0, 1, 1, 2), 'my A');

        // next first-card attempt anywhere triggers 3-A removal first
        await assert.rejects(board.flip('p', 0, 0)); // 1-A after removal

        state = await board.look('p');
        assert.strictEqual(cellAt(state, 0, 0, 1, 2), 'none');
        assert.strictEqual(cellAt(state, 0, 1, 1, 2), 'none');
    });

    it('1-C: first flip of already-face-up, uncontrolled card takes control without blocking', async () => {
        const board = new Board(1, 2, ['A', 'B']);

        // Player p1: mismatch to leave cards up but uncontrolled
        await board.flip('p1', 0, 0);
        await board.flip('p1', 0, 1);

        let state = await board.look('p1');
        assert.ok(cellAt(state, 0, 0, 1, 2).startsWith('up '));
        assert.ok(cellAt(state, 0, 1, 1, 2).startsWith('up '));

        // Player p2 takes control of B at (0,1) as first card using 1-C
        const state2 = await board.flip('p2', 0, 1);
        assert.strictEqual(cellAt(state2, 0, 1, 1, 2), 'my B');
    });

    it('2-B: second-card flip to a controlled card fails, does not block, relinquishes first', async () => {
        const board = new Board(1, 2, ['A', 'B']);

        // First card A
        await board.flip('p', 0, 0);

        // Second card tries A again (face up, controlled by p)
        await assert.rejects(board.flip('p', 0, 0));

        const state = await board.look('p');
        // First card should still be face up but no longer controlled
        assert.ok(cellAt(state, 0, 0, 1, 2).startsWith('up '));
    });
});

describe('Board concurrency-style behaviors', () => {

    it('1-D: contending for a first card causes waiting, not failure', async () => {
        const board = new Board(1, 2, ['A', 'B']);

        // p1 flips first card (0,0)
        const p1First = board.flip('p1', 0, 0);
        await p1First;

        // p2 flips same first card and must wait
        const p2FirstPromise = board.flip('p2', 0, 0);

        // while p2 waits, p1 finishes a mismatching pair to relinquish control
        await board.flip('p1', 0, 1); // second card B

        const p2State = await p2FirstPromise; // should now complete
        assert.strictEqual(cellAt(p2State, 0, 0, 1, 2), 'my A');
    });

    it('watch() resolves when visibility changes', async () => {
        const board = new Board(1, 1, ['A']);

        const watchPromise = board.watch('p');

        // trigger visibility change
        await board.flip('p', 0, 0);

        const state = await watchPromise;
        assert.ok(cellAt(state, 0, 0, 1, 1).startsWith('my '));
    });
});
