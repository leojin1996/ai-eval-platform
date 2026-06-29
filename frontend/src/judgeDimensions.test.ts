import { describe, it, expect } from "vitest";
import { dimensionLabel, mergeAnalysisInstructions, mergeJudgeInstructions } from "./judgeDimensions";
import { translate } from "./i18n";

describe("judgeDimensions", () => {
  it("translates known dimension ids", () => {
    const t = (key: Parameters<typeof translate>[1]) => translate("zh", key);
    expect(dimensionLabel("correctness", t)).toBe("正确性");
    expect(dimensionLabel("custom_dim", t)).toBe("custom_dim");
  });

  it("merges judge language rule with custom instructions", () => {
    expect(mergeJudgeInstructions("en", "Be strict.")).toContain("Write all rationale");
    expect(mergeJudgeInstructions("en", "Be strict.")).toContain("Be strict.");
    expect(mergeJudgeInstructions("zh", "")).toContain("简体中文");
  });

  it("merges analysis language rule with custom instructions", () => {
    expect(mergeAnalysisInstructions("zh", "关注 SQL 生成。")).toContain("简体中文");
    expect(mergeAnalysisInstructions("zh", "关注 SQL 生成。")).toContain("关注 SQL 生成。");
  });
});
