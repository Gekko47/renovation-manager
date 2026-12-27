import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { useState } from "react";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";

import { Button } from "@/components/ui/button";
import { Combobox } from "@/components/ui/combobox";
import { Dialog } from "@/components/ui/dialog";
import {
  Menu,
  MenuContent,
  MenuItem,
  MenuLabel,
  MenuTrigger,
} from "@/components/ui/menu";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import { Sheet } from "@/components/ui/sheet";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ToastProvider, useToast } from "@/components/ui/toast";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";

beforeAll(() => {
  // Radix overlays measure/focus nodes; jsdom lacks these layout helpers.
  if (!window.ResizeObserver) {
    window.ResizeObserver = class ResizeObserver {
      observe() {}
      unobserve() {}
      disconnect() {}
    };
  }
  if (!Element.prototype.scrollIntoView) {
    Element.prototype.scrollIntoView = () => undefined;
  }
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function ModalHarness({ kind }: { kind: "dialog" | "sheet" }) {
  const [open, setOpen] = useState(false);
  return kind === "dialog" ? (
    <Dialog
      open={open}
      onOpenChange={setOpen}
      trigger={<Button>Open dialog</Button>}
      title="Test dialog"
      description="Dialog description"
      footer={<Button onClick={() => setOpen(false)}>Done</Button>}
    >
      <p>Dialog content</p>
    </Dialog>
  ) : (
    <Sheet
      open={open}
      onOpenChange={setOpen}
      trigger={<Button>Open sheet</Button>}
      title="Test sheet"
      description="Sheet description"
      footer={<Button onClick={() => setOpen(false)}>Save</Button>}
    >
      <p>Sheet content</p>
    </Sheet>
  );
}

describe("Dialog and Sheet", () => {
  it("opens labelled dialog, closes on Escape and returns focus to trigger", async () => {
    render(<ModalHarness kind="dialog" />);
    const trigger = screen.getByRole("button", { name: "Open dialog" });
    fireEvent.click(trigger);
    const dialog = await screen.findByRole("dialog", { name: "Test dialog" });
    expect(dialog.textContent).toContain("Dialog content");
    expect(dialog.getAttribute("aria-describedby")).toBeTruthy();
    fireEvent.keyDown(dialog, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await waitFor(() => expect(document.activeElement).toBe(trigger));
  });

  it("renders sheet as responsive bottom sheet / centred dialog", async () => {
    render(<ModalHarness kind="sheet" />);
    fireEvent.click(screen.getByRole("button", { name: "Open sheet" }));
    const sheet = await screen.findByRole("dialog", { name: "Test sheet" });
    expect(sheet.getAttribute("data-variant")).toBe("sheet");
    expect(sheet.className).toContain("rounded-t-sheet");
    expect(sheet.className).toContain("md:rounded-card");
    expect(sheet.className).toContain("md:w-[min(32rem");
    fireEvent.keyDown(sheet, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });
});

describe("Sheet opened from elsewhere", () => {
  it("returns focus to the button that opened it", async () => {
    function Page() {
      const [open, setOpen] = useState(false);
      return (
        <>
          <button onClick={() => setOpen(true)}>Add</button>
          <Sheet open={open} onOpenChange={setOpen} title="Add something">
            <input aria-label="Name" />
          </Sheet>
        </>
      );
    }
    render(<Page />);
    const button = screen.getByRole("button", { name: "Add" });
    button.focus();
    fireEvent.click(button);
    await screen.findByRole("dialog");
    expect(document.activeElement).not.toBe(button);
    fireEvent.keyDown(document.activeElement ?? document.body, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await waitFor(() => expect(document.activeElement).toBe(button));
  });
});

describe("Combobox", () => {
  const options = [
    { value: "kitchen", label: "Kitchen" },
    { value: "bathroom", label: "Bathroom" },
    { value: "bedroom", label: "Bedroom" },
  ];

  function Harness() {
    const [value, setValue] = useState("kitchen");
    return (
      <Combobox
        id="room-combobox"
        label="Room"
        options={options}
        value={value}
        onValueChange={setValue}
        hint="Search and choose."
      />
    );
  }

  it("opens a sheet-styled dialog, filters options and selects with keyboard", async () => {
    render(<Harness />);
    const trigger = screen.getByLabelText("Room");
    expect(trigger.textContent).toContain("Kitchen");
    expect(trigger.getAttribute("aria-describedby")).toBe("room-combobox-hint");
    fireEvent.click(trigger);
    const dialog = await screen.findByRole("dialog", { name: "Room" });
    expect(dialog.className).toContain("rounded-t-sheet");
    expect(dialog.className).toContain("md:rounded-card");
    const input = screen.getByRole("combobox", { name: "Search…" });
    fireEvent.change(input, { target: { value: "bath" } });
    expect(screen.getByRole("option", { name: "Bathroom" })).toBeTruthy();
    expect(screen.queryByRole("option", { name: "Kitchen" })).toBeNull();
    fireEvent.keyDown(input, { key: "Enter" });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(screen.getByLabelText("Room").textContent).toContain("Bathroom");
  });

  it("supports Arrow keys, empty results and Escape close", async () => {
    render(<Harness />);
    fireEvent.click(screen.getByLabelText("Room"));
    const input = await screen.findByRole("combobox", { name: "Search…" });
    fireEvent.keyDown(input, { key: "ArrowDown" });
    fireEvent.keyDown(input, { key: "ArrowUp" });
    fireEvent.change(input, { target: { value: "zzz" } });
    expect(screen.getByRole("status").textContent).toContain("No matches.");
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });

  it("renders hint and error wiring on the trigger", () => {
    render(
      <Combobox
        id="room-error"
        label="Room"
        options={options}
        value=""
        onValueChange={() => undefined}
        placeholder="Pick a room"
        hint="Choose one."
        error="Room is required."
      />,
    );
    const trigger = screen.getByLabelText("Room");
    expect(trigger.textContent).toContain("Pick a room");
    expect(trigger.getAttribute("aria-describedby")).toBe(
      "room-error-hint room-error-error",
    );
    expect(trigger.className).toContain("border-danger");
  });
});

describe("Menu, Popover and Tooltip", () => {
  it("opens menu via keyboard, selects an item and closes with Escape", async () => {
    const onSelect = vi.fn();
    render(
      <Menu>
        <MenuTrigger asChild>
          <Button variant="secondary">Open menu</Button>
        </MenuTrigger>
        <MenuContent>
          <MenuLabel>Actions</MenuLabel>
          <MenuItem onSelect={onSelect}>Edit room</MenuItem>
          <MenuItem>Archive room</MenuItem>
        </MenuContent>
      </Menu>,
    );
    const trigger = screen.getByRole("button", { name: "Open menu" });
    trigger.focus();
    fireEvent.keyDown(trigger, { key: "Enter" });
    const item = await screen.findByRole("menuitem", { name: "Edit room" });
    expect(screen.getByText("Actions")).toBeTruthy();
    fireEvent.click(item);
    expect(onSelect).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(screen.queryByRole("menu")).toBeNull());
  });

  it("opens popover and closes on Escape", async () => {
    render(
      <Popover>
        <PopoverTrigger asChild>
          <Button variant="secondary">Open popover</Button>
        </PopoverTrigger>
        <PopoverContent>Popover body</PopoverContent>
      </Popover>,
    );
    const trigger = screen.getByRole("button", { name: "Open popover" });
    fireEvent.click(trigger);
    expect(await screen.findByText("Popover body")).toBeTruthy();
    fireEvent.keyDown(document.activeElement ?? document.body, { key: "Escape" });
    await waitFor(() => expect(screen.queryByText("Popover body")).toBeNull());
  });

  it("shows tooltip on focus and links it to the trigger", async () => {
    render(
      <TooltipProvider delayDuration={0}>
        <Tooltip>
          <TooltipTrigger asChild>
            <Button variant="secondary">Show hint</Button>
          </TooltipTrigger>
          <TooltipContent>Helpful hint</TooltipContent>
        </Tooltip>
      </TooltipProvider>,
    );
    const trigger = screen.getByRole("button", { name: "Show hint" });
    fireEvent.focus(trigger);
    expect(await screen.findByRole("tooltip")).toBeTruthy();
    expect(screen.getByRole("tooltip").textContent).toContain("Helpful hint");
  });
});

describe("Tabs", () => {
  it("uses tab semantics and changes panel with keyboard", async () => {
    render(
      <Tabs defaultValue="items">
        <TabsList aria-label="Room tabs">
          <TabsTrigger value="items">Items</TabsTrigger>
          <TabsTrigger value="files">Files</TabsTrigger>
        </TabsList>
        <TabsContent value="items">Items panel</TabsContent>
        <TabsContent value="files">Files panel</TabsContent>
      </Tabs>,
    );
    const itemsTab = screen.getByRole("tab", { name: "Items" });
    const filesTab = screen.getByRole("tab", { name: "Files" });
    expect(itemsTab.getAttribute("aria-selected")).toBe("true");
    expect(screen.getByRole("tabpanel").textContent).toContain("Items panel");
    itemsTab.focus();
    fireEvent.keyDown(itemsTab, { key: "ArrowRight" });
    await waitFor(() =>
      expect(filesTab.getAttribute("aria-selected")).toBe("true"),
    );
    expect(screen.getByRole("tabpanel").textContent).toContain("Files panel");
  });
});

describe("Toast", () => {
  function ToastHarness({ action }: { action?: () => void }) {
    const { showToast } = useToast();
    return (
      <div>
        <Button
          onClick={() =>
            showToast({
              message: "Room added",
              actionLabel: action ? "View" : undefined,
              onAction: action,
            })
          }
        >
          First
        </Button>
        <Button
          onClick={() => showToast({ message: "Store added" })}
        >
          Second
        </Button>
      </div>
    );
  }

  it("announces one toast in a live region and runs its action", () => {
    vi.useFakeTimers();
    try {
      const onAction = vi.fn();
      render(
        <ToastProvider>
          <ToastHarness action={onAction} />
        </ToastProvider>,
      );
      fireEvent.click(screen.getByRole("button", { name: "First" }));
      expect(screen.getByRole("status").textContent).toContain("Room added");
      fireEvent.click(screen.getByRole("button", { name: "View" }));
      expect(onAction).toHaveBeenCalledTimes(1);
      expect(screen.queryByRole("status")).toBeNull();

      fireEvent.click(screen.getByRole("button", { name: "First" }));
      fireEvent.click(screen.getByRole("button", { name: "Second" }));
      expect(screen.getAllByRole("status")).toHaveLength(1);
      expect(screen.getByRole("status").textContent).toContain("Store added");

      act(() => {
        vi.advanceTimersByTime(5000);
      });
      expect(screen.queryByRole("status")).toBeNull();
    } finally {
      vi.useRealTimers();
    }
  });

  it("dismisses from the close button", () => {
    render(
      <ToastProvider>
        <ToastHarness />
      </ToastProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: "First" }));
    expect(screen.getByRole("status").textContent).toContain("Room added");
    fireEvent.click(screen.getByRole("button", { name: "Dismiss notification" }));
    expect(screen.queryByRole("status")).toBeNull();
  });
});
