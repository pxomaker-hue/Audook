import axios from 'axios';
import { clearBlobCacheForTests, getBlobUrl, MAX_CONCURRENT } from './blobCache';

jest.mock('axios');
const mockedGet = axios.get as jest.Mock;

beforeEach(() => {
  clearBlobCacheForTests();
  mockedGet.mockReset();
  let n = 0;
  (URL as any).createObjectURL = jest.fn(() => `blob:${++n}`);
  (URL as any).revokeObjectURL = jest.fn();
});

it('downloads an image once and reuses its blob URL', async () => {
  mockedGet.mockResolvedValue({ data: new Blob(['x']) });
  const first = await getBlobUrl('http://nas/cover?v=1');
  const second = await getBlobUrl('http://nas/cover?v=1');
  expect(first).toBe(second);
  expect(mockedGet).toHaveBeenCalledTimes(1);
});

it('retries an image whose download failed', async () => {
  mockedGet.mockRejectedValueOnce(new Error('offline')).mockResolvedValue({ data: new Blob(['x']) });
  await expect(getBlobUrl('http://nas/a')).rejects.toThrow('offline');
  await expect(getBlobUrl('http://nas/a')).resolves.toMatch(/^blob:/);
  expect(mockedGet).toHaveBeenCalledTimes(2);
});

it(`runs at most ${MAX_CONCURRENT} downloads at once`, async () => {
  const pending: Array<() => void> = [];
  mockedGet.mockImplementation(() => new Promise((resolve) => pending.push(() => resolve({ data: new Blob(['x']) }))));
  const all = Array.from({ length: MAX_CONCURRENT + 3 }, (_, i) => getBlobUrl(`http://nas/${i}`));
  await Promise.resolve();
  expect(mockedGet).toHaveBeenCalledTimes(MAX_CONCURRENT);
  while (pending.length) {
    pending.shift()!();
    await new Promise((r) => setTimeout(r, 0));
  }
  await Promise.all(all);
  expect(mockedGet).toHaveBeenCalledTimes(MAX_CONCURRENT + 3);
});
