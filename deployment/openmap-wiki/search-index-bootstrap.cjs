'use strict';

// TheTree assigns documentIndex from MEILISEARCH_INDEX but does not create
// that index during normal startup. Register before main.js loads its schemas;
// MongoDB's connected event fires after the synchronous schema registration.
const mongoose = require('mongoose');

let running = false;
let initialized = false;

const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

async function waitForTask(client, task) {
    if(task?.taskUid != null) await client.waitForTask(task.taskUid, { timeOutMs: 120000 });
}

async function initializeSearchIndex() {
    if(running || initialized) return;
    if(!process.env.MEILISEARCH_HOST || !process.env.MEILISEARCH_INDEX) {
        console.log('[search-index] MeiliSearch is not configured; skipping bootstrap.');
        return;
    }

    running = true;
    const indexUid = process.env.MEILISEARCH_INDEX;

    try {
        // Give the separately deployed Render service time to wake up.
        let index;
        let created = false;
        for(let attempt = 1; attempt <= 12; attempt++) {
            try {
                const client = global.MeiliSearch;
                if(!client) throw new Error('TheTree MeiliSearch client is not initialized.');

                try {
                    index = await client.getIndex(indexUid);
                } catch(error) {
                    if(error?.code !== 'index_not_found') throw error;
                    const task = await client.createIndex(indexUid, { primaryKey: 'uuid' });
                    await waitForTask(client, task);
                    index = client.index(indexUid);
                    created = true;
                }
                break;
            } catch(error) {
                if(attempt === 12) throw error;
                console.warn(`[search-index] MeiliSearch unavailable (attempt ${attempt}/12); retrying.`);
                await sleep(5000);
            }
        }

        index ??= global.MeiliSearch.index(indexUid);
        global.documentIndex = index;

        const settingsTask = await index.updateSettings({
            searchableAttributes: ['choseong', 'title', 'content', 'raw'],
            filterableAttributes: ['namespace', 'title', 'anyoneReadable']
        });
        await waitForTask(global.MeiliSearch, settingsTask);

        if(created) {
            // Rebuild only when the index was absent. Existing indexes are
            // preserved; this avoids deleting search data on every restart.
            const History = mongoose.models.History;
            if(!History) throw new Error('History model is not registered yet.');

            const revisions = await History.find({ latest: true }).lean();
            const postHistorySave = require('/usr/src/app/utils/docUtils').postHistorySave;
            const batchSize = 5;
            for(let offset = 0; offset < revisions.length; offset += batchSize) {
                await Promise.all(revisions.slice(offset, offset + batchSize).map(
                    revision => postHistorySave(revision, false, true)
                ));
            }
            console.log(`[search-index] Created "${indexUid}" and rebuilt ${revisions.length} latest revisions.`);
        } else {
            console.log(`[search-index] Index "${indexUid}" is available; existing documents preserved.`);
        }

        initialized = true;
    } catch(error) {
        console.error('[search-index] Bootstrap failed; it will retry after the next MongoDB connection.', error);
    } finally {
        running = false;
    }
}

mongoose.connection.on('connected', () => {
    // Defer until main.js has finished registering all Mongoose models.
    setImmediate(() => initializeSearchIndex().catch(error => {
        console.error('[search-index] Unexpected bootstrap error.', error);
    }));
});
