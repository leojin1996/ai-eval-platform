import { describe, it, expect } from "vitest";
import {
  DEFAULT_PRESET_ID,
  TARGET_PRESETS,
  parseJsonObject,
  parseTargetImportJson,
} from "./targetPresets";

describe("targetPresets", () => {
  it("includes AnChenChat and sales presets", () => {
    const ids = TARGET_PRESETS.map((preset) => preset.id);
    expect(ids).toContain(DEFAULT_PRESET_ID);
    expect(ids).toContain("anchenchat-complete");
    expect(ids).toContain("sales-query");
  });

  it("parses import JSON", () => {
    const parsed = parseTargetImportJson('{"name":"x","endpoint_path":"/chat/complete"}');
    expect(parsed.ok).toBe(true);
    if (parsed.ok) {
      expect(parsed.value.name).toBe("x");
      expect(parsed.value.endpoint_path).toBe("/chat/complete");
    }
  });

  it("rejects invalid JSON objects in template fields", () => {
    const parsed = parseJsonObject("[1,2]", "request template");
    expect(parsed.ok).toBe(false);
  });
});
