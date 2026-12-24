import { fireEvent, render, screen } from "@testing-library/react";

import type { Zone } from "../api/types";
import { ZoneEditor } from "./Areas";

describe("ZoneEditor", () => {
  it("creates a zone from clicks, in coordinates relative to the frame", () => {
    const onChange = vi.fn<(z: Zone[]) => void>();
    const { container } = render(<ZoneEditor preview={null} zones={[]} onChange={onChange} editable />);
    const svg = container.querySelector("svg")!;
    svg.getBoundingClientRect = () => ({ left: 0, top: 0, width: 200, height: 100 }) as DOMRect;

    fireEvent.click(svg, { clientX: 100, clientY: 50 });
    fireEvent.click(svg, { clientX: 200, clientY: 50 });
    fireEvent.click(svg, { clientX: 200, clientY: 100 });
    fireEvent.change(screen.getByPlaceholderText(/Zone name/), { target: { value: "Crane" } });
    fireEvent.click(screen.getByRole("button", { name: /Add zone/ }));

    expect(onChange).toHaveBeenCalledWith([{ name: "Crane", polygon: [[0.5, 0.5], [1, 0.5], [1, 1]] }]);
  });

  it("is read only for non admins", () => {
    render(<ZoneEditor preview={null} zones={[{ name: "Gate", polygon: [[0, 0], [1, 0], [1, 1]] }]} onChange={() => {}} editable={false} />);
    expect(screen.queryByRole("button", { name: /Add zone/ })).toBeNull();
    expect(screen.getByText("Gate")).toBeInTheDocument();
  });
});
