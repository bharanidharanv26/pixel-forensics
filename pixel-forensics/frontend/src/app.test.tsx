// @vitest-environment jsdom
import { test, expect, afterEach } from "vitest";
import { render, screen, fireEvent, cleanup } from "@testing-library/react";
import Landing from "./pages/Landing";
import { Viewer } from "./components/Viewer";
import { useEditor, defaults } from "./stores/editor";
import { validate } from "./services/api";

afterEach(cleanup);
test("sample slider reveals the measured heatmap", () => {
  render(<Landing start={() => {}} google={false} error="" />);
  fireEvent.change(screen.getByRole("slider"), { target: { value: 20 } });
  expect(screen.getByAltText(/Noise heatmap/).style.clipPath).toContain("20%");
  fireEvent.click(screen.getByLabelText("Next analysis"));
  expect(screen.getByAltText("FFT spectrum")).toBeTruthy();
});
test("editor keeps reversible state and truncates redo on new input", () => {
  const { reset, commit, undo, redo } = useEditor.getState();
  reset();
  commit({ settings: { ...defaults, noise: 42 } });
  undo();
  expect(useEditor.getState().present.settings.noise).toBe(18);
  redo();
  expect(useEditor.getState().present.settings.noise).toBe(42);
  undo();
  commit({ strokes: [{ size: 5, tool: "Protect", points: [[1, 2]] }] });
  expect(useEditor.getState().future).toHaveLength(0);
  reset();
});
test("side by side zoom is synchronized", () => {
  const view = render(<Viewer side src="a" second="b" />);
  fireEvent.click(screen.getByLabelText("Zoom in"));
  const panes = view.container.querySelectorAll<HTMLElement>(".plane");
  expect(panes[0].style.transform).toContain("1.25");
  expect(panes[1].style.transform).toBe(panes[0].style.transform);
});
test("invalid image is rejected before upload", () => {
  expect(() =>
    validate([new File(["text"], "file.txt", { type: "text/plain" })]),
  ).toThrow("JPEG");
});
test("a file selection starts analysis directly without credentials", () => {
  let received: File | undefined;
  render(
    <Landing
      start={(file) => {
        received = file;
      }}
      google={false}
      error=""
    />,
  );
  const file = new File(["image"], "test.png", { type: "image/png" });
  fireEvent.change(screen.getByLabelText("Select image"), {
    target: { files: [file] },
  });
  expect(received).toBe(file);
  expect(screen.queryByText(/sign in|register/i)).toBeNull();
});
