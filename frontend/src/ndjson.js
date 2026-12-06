/**
 * Reading a streamed answer.
 *
 * The back-end sends an analysis as newline-delimited JSON (NDJSON): one JSON object per line, each
 * sent the moment its panel is ready. A network chunk can end in the middle of a line, so text is
 * collected until a newline arrives.
 */

/**
 * Yield every JSON object of a streamed response, as soon as its line is complete.
 *
 * @param {Response} response a fetch response whose body is NDJSON
 * @returns {AsyncGenerator<object>}
 */
export async function* readNdjson(response) {
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let newline = buffer.indexOf('\n');
      while (newline >= 0) {
        const line = buffer.slice(0, newline);
        buffer = buffer.slice(newline + 1);
        if (line.trim()) yield parseLine(line);
        newline = buffer.indexOf('\n');
      }
    }
    buffer += decoder.decode();
    if (buffer.trim()) yield parseLine(buffer);
  } finally {
    await reader.cancel().catch(() => {}); // stops the download when the caller stops reading early
  }
}

function parseLine(line) {
  try {
    return JSON.parse(line);
  } catch {
    throw new Error('The server sent an answer that could not be read.');
  }
}
