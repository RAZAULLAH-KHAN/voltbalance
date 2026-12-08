import { describe, expect, it } from "vitest";
import { deltaPct, num, pm, slotClock, toCSV } from "./format";

describe("format utils", () => {
  it("slot clock", () => {
    expect(slotClock(0)).toBe("00:00");
    expect(slotClock(34)).toBe("17:00");
    expect(slotClock(47)).toBe("23:30");
  });
  it("numbers and mean ± std", () => {
    expect(num(1234.567, 1)).toBe("1,234.6");
    expect(pm(10, 0.5, 1)).toBe("10.0 ± 0.5");
    expect(num(null)).toBe("—");
  });
  it("delta and csv", () => {
    expect(deltaPct(80, 100)).toBe(-20);
    expect(toCSV([{ a: 1, b: "x,y" }])).toBe('a,b\n1,"x,y"');
  });
});
