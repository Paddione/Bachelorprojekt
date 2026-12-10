import { describe, it, expect, beforeEach } from 'vitest';
import { inArray } from 'drizzle-orm';
import { db } from '../db';
import { videos } from '@shared/schema';
import { bulkUpsertVideos, listVideos } from './persistence';

function mockRes() {
  const res: any = { headers: {}, statusCode: 200 };
  res.setHeader = (k: string, v: string) => {
    res.headers[k] = v;
  };
  res.status = (code: number) => {
    res.statusCode = code;
    return res;
  };
  res.json = (payload: any) => {
    res.body = payload;
    return res;
  };
  res.send = (payload: any) => {
    res.body = payload;
    return res;
  };
  return res;
}

const TEST_IDS = ['persist-test-1', 'persist-test-2'];

function makeVideo(id: string, displayName: string, withThumbnail = true) {
  return {
    id,
    filename: `${displayName}.mp4`,
    displayName,
    path: `/persist-test/${displayName}.mp4`,
    size: 1_000_000,
    lastModified: '2026-12-10T00:00:00.000Z',
    metadata: { duration: 60, width: 1920, height: 1080 },
    categories: {
      age: [],
      physical: [],
      ethnicity: [],
      relationship: [],
      acts: [],
      setting: [],
      quality: ['hd'],
      performer: [],
    },
    customCategories: {},
    thumbnail: withThumbnail
      ? { dataUrl: 'data:image/png;base64,iVBORw0KGgo=', generated: true, timestamp: '2026-12-10T00:00:00.000Z' }
      : null,
    rootKey: 'persist-test-root',
  };
}

describe('persistence routes (bulkUpsertVideos + listVideos)', () => {
  beforeEach(async () => {
    if (db) {
      await db.delete(videos).where(inArray(videos.id, TEST_IDS));
    }
  });

  it('marks videos with thumbnails as completed so listVideos returns them after reload (#7381)', async () => {
    const upsertRes = mockRes();
    await bulkUpsertVideos(
      { body: { videos: [makeVideo('persist-test-1', 'alpha'), makeVideo('persist-test-2', 'bravo')] } } as any,
      upsertRes,
    );
    expect(upsertRes.statusCode).toBe(200);
    expect(upsertRes.body).toEqual({ upserted: 2 });

    const listRes = mockRes();
    await listVideos({ query: {} } as any, listRes);
    expect(listRes.statusCode).toBe(200);
    const ids = (listRes.body as Array<{ id: string }>).map((v) => v.id).sort();
    expect(ids).toEqual(['persist-test-1', 'persist-test-2']);
  });

  it('updates each row independently on multi-row conflict upsert (#7381)', async () => {
    await bulkUpsertVideos(
      { body: { videos: [makeVideo('persist-test-1', 'alpha-v1'), makeVideo('persist-test-2', 'bravo-v1')] } } as any,
      mockRes(),
    );

    const updateRes = mockRes();
    await bulkUpsertVideos(
      { body: { videos: [makeVideo('persist-test-1', 'alpha-v2'), makeVideo('persist-test-2', 'bravo-v2')] } } as any,
      updateRes,
    );
    expect(updateRes.statusCode).toBe(200);

    const listRes = mockRes();
    await listVideos({ query: {} } as any, listRes);
    const byId = new Map((listRes.body as Array<any>).map((v) => [v.id, v]));
    expect(byId.get('persist-test-1')?.displayName).toBe('alpha-v2');
    expect(byId.get('persist-test-2')?.displayName).toBe('bravo-v2');
  });
});
