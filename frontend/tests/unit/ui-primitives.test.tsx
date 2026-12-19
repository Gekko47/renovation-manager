import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ChipGroup } from "@/components/ui/chip-group";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ListRow, RowGroup } from "@/components/ui/list-row";
import { PageContainer } from "@/components/ui/page-container";
import { PageHeader } from "@/components/ui/page-header";
import { Progress } from "@/components/ui/progress";
import { Select } from "@/components/ui/select";
import { Stat } from "@/components/ui/stat";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  Skeleton,
} from "@/components/ui/states";
import { StatusChip } from "@/components/ui/status-chip";
import { Stepper } from "@/components/ui/stepper";
import { Swatch } from "@/components/ui/swatch";
import { Textarea } from "@/components/ui/textarea";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("Button", () => {
  it("renders variants, sizes and legacy aliases with a default button type", () => {
    render(
      <div>
        <Button>Primary action</Button>
        <Button variant="add">Add room</Button>
        <Button variant="secondary" size="compact">
          Compact
        </Button>
        <Button variant="ghost">Ghost</Button>
        <Button variant="destructive">Delete</Button>
        <Button variant="outline" size="sm">
          Legacy outline
        </Button>
        <Button variant="default">Legacy default</Button>
        <Button disabled>Disabled</Button>
      </div>,
    );
    for (const name of [
      "Primary action",
      "Add room",
      "Compact",
      "Ghost",
      "Delete",
      "Legacy outline",
      "Legacy default",
      "Disabled",
    ]) {
      expect(screen.getByRole("button", { name })).toBeTruthy();
    }
    expect((screen.getByRole("button", { name: "Disabled" }) as HTMLButtonElement).disabled).toBe(
      true,
    );
    expect(
      screen.getByRole("button", { name: "Primary action" }).getAttribute("type"),
    ).toBe("button");
  });

  it("supports icon-only buttons with an accessible name", () => {
    render(
      <Button iconOnly aria-label="Add item">
        +
      </Button>,
    );
    const button = screen.getByRole("button", { name: "Add item" });
    expect(button).toBeTruthy();
    expect(button.className).toContain("w-11");
  });

  it("runs click handlers", () => {
    const onClick = vi.fn();
    render(<Button onClick={onClick}>Run</Button>);
    fireEvent.click(screen.getByRole("button", { name: "Run" }));
    expect(onClick).toHaveBeenCalledTimes(1);
  });
});

describe("Field and inputs", () => {
  it("ties label, hint and error to the input via aria attributes", () => {
    render(
      <Field
        id="room-name"
        label="Room name"
        hint="Shown on the schedule."
        error="Enter a room name."
        required
      >
        <Input />
      </Field>,
    );
    const input = screen.getByLabelText("Room name");
    expect(input.getAttribute("id")).toBe("room-name");
    expect(input.getAttribute("aria-describedby")).toBe(
      "room-name-hint room-name-error",
    );
    expect(input.getAttribute("aria-invalid")).toBe("true");
    expect((input as HTMLInputElement).required).toBe(true);
    expect(screen.getByText("Shown on the schedule.").getAttribute("id")).toBe(
      "room-name-hint",
    );
    expect(screen.getByText("Enter a room name.").getAttribute("id")).toBe(
      "room-name-error",
    );
  });

  it("renders labelled textarea and select controls including disabled state", () => {
    render(
      <div>
        <Label htmlFor="notes">Notes</Label>
        <Textarea id="notes" disabled />
        <Label htmlFor="type">Room type</Label>
        <Select id="type" defaultValue="kitchen">
          <option value="kitchen">Kitchen</option>
          <option value="bathroom">Bathroom</option>
        </Select>
      </div>,
    );
    expect((screen.getByLabelText("Notes") as HTMLTextAreaElement).disabled).toBe(
      true,
    );
    const select = screen.getByLabelText("Room type") as HTMLSelectElement;
    expect(select.value).toBe("kitchen");
    expect(Array.from(select.options).map((option) => option.value)).toEqual([
      "kitchen",
      "bathroom",
    ]);
  });
});

function ChipHarness() {
  const [single, setSingle] = useState("kitchen");
  const [multi, setMulti] = useState<string[]>(["kitchen"]);
  return (
    <div>
      <ChipGroup
        label="Room type"
        options={[
          { value: "kitchen", label: "Kitchen" },
          { value: "bathroom", label: "Bathroom" },
        ]}
        value={single}
        onChange={setSingle}
      />
      <ChipGroup
        label="Work types"
        multiple
        options={[
          { value: "kitchen", label: "Kitchen" },
          { value: "bathroom", label: "Bathroom" },
        ]}
        values={multi}
        onChange={setMulti}
      />
      <p data-testid="single">{single}</p>
      <p data-testid="multi">{multi.join(",")}</p>
    </div>
  );
}

describe("ChipGroup", () => {
  it("uses radio semantics for single and checkbox semantics for multi", () => {
    render(<ChipHarness />);
    const kitchenRadio = screen.getByRole("radio", {
      name: "Kitchen",
    }) as HTMLInputElement;
    const bathroomRadio = screen.getByRole("radio", {
      name: "Bathroom",
    }) as HTMLInputElement;
    expect(kitchenRadio.checked).toBe(true);
    fireEvent.click(bathroomRadio);
    expect(bathroomRadio.checked).toBe(true);
    expect(screen.getByTestId("single").textContent).toBe("bathroom");

    const kitchenCheckbox = screen.getAllByRole("checkbox", {
      name: "Kitchen",
    })[0] as HTMLInputElement;
    const bathroomCheckbox = screen.getAllByRole("checkbox", {
      name: "Bathroom",
    })[0] as HTMLInputElement;
    fireEvent.click(bathroomCheckbox);
    expect(kitchenCheckbox.checked).toBe(true);
    expect(bathroomCheckbox.checked).toBe(true);
    expect(screen.getByTestId("multi").textContent).toBe("kitchen,bathroom");
    fireEvent.click(kitchenCheckbox);
    expect(screen.getByTestId("multi").textContent).toBe("bathroom");
  });

  it("renders hint/error wiring", () => {
    render(
      <ChipGroup
        label="Room type"
        options={[{ value: "kitchen", label: "Kitchen" }]}
        value=""
        onChange={() => undefined}
        hint="Pick one."
        error="Choose a room type."
      />,
    );
    const group = screen.getByRole("group", { name: "Room type" });
    expect(group.getAttribute("aria-describedby")).toBeTruthy();
    expect(screen.getByText("Pick one.")).toBeTruthy();
    expect(screen.getByText("Choose a room type.")).toBeTruthy();
  });
});

describe("Badge, StatusChip and Swatch", () => {
  it("shows status text and tone for requirement and option statuses", () => {
    render(
      <div>
        <StatusChip status="awaiting_decision" />
        <StatusChip kind="option" status="rejected" />
        <Badge variant="sage">Approved</Badge>
        <Swatch roomType="kitchen" />
      </div>,
    );
    expect(screen.getByText("Awaiting decision")).toBeTruthy();
    expect(screen.getByText("Rejected")).toBeTruthy();
    expect(screen.getByText("Approved")).toBeTruthy();
    const swatch = screen.getByText("Kitchen");
    expect(swatch.getAttribute("data-swatch")).toBe("kitchen");
    expect(swatch.className).toContain("bg-swatch-sage");
  });
});

describe("Rows, cards, layout and states", () => {
  it("renders row group with list rows and trailing content", () => {
    render(
      <RowGroup aria-label="Rooms">
        <ListRow
          leading={<Swatch roomType="kitchen" />}
          title="Kitchen"
          subtitle="4 of 6 items decided"
          trailing={<Badge>Open</Badge>}
        />
        <ListRow title="Hallway" subtitle="No items" />
      </RowGroup>,
    );
    const list = screen.getByRole("list", { name: "Rooms" });
    expect(list.querySelectorAll("li")).toHaveLength(2);
    expect(list.textContent).toContain("Kitchen");
    expect(screen.getByText("4 of 6 items decided")).toBeTruthy();
    expect(screen.getByText("Open")).toBeTruthy();
  });

  it("renders Card, PageHeader and PageContainer widths", () => {
    const { container } = render(
      <PageContainer size="wide">
        <PageHeader
          title="Rooms"
          subtitle="Plan each room."
          actions={<Button>Add room</Button>}
        />
        <Card>Card body</Card>
      </PageContainer>,
    );
    expect(screen.getByRole("heading", { level: 1, name: "Rooms" })).toBeTruthy();
    expect(screen.getByText("Plan each room.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Add room" })).toBeTruthy();
    expect(screen.getByText("Card body")).toBeTruthy();
    const wrapper = container.querySelector("[data-page-container]");
    expect(wrapper?.getAttribute("data-page-container")).toBe("wide");
    expect(wrapper?.className).toContain("max-w-wide");
  });

  it("has accessible status/alert states", () => {
    render(
      <div>
        <EmptyState
          title="No rooms yet"
          message="Add the first room."
          action={<Button>Add room</Button>}
        />
        <LoadingState label="Loading rooms…" rows={2} />
        <ErrorState message="Couldn't load the room." />
        <Skeleton className="w-10" />
      </div>,
    );
    const statuses = screen.getAllByRole("status");
    expect(statuses.some((node) => node.textContent?.includes("No rooms yet"))).toBe(
      true,
    );
    expect(
      statuses.some((node) => node.textContent?.includes("Loading rooms…")),
    ).toBe(true);
    expect(screen.getByRole("alert").textContent).toContain(
      "Couldn't load the room.",
    );
  });

  it("renders Stepper, Progress and Stat with numeric/accessible values", () => {
    const onStepChange = vi.fn();
    render(
      <div>
        <Stepper
          steps={[
            { id: "store", label: "Store" },
            { id: "items", label: "Items" },
          ]}
          current="store"
          onStepChange={onStepChange}
        />
        <Progress value={3} max={5} label="Items decided" />
        <Stat label="Rooms" value="5" hint="1 without items" />
      </div>,
    );
    const current = screen.getByRole("button", { name: /Store/ });
    expect(current.getAttribute("aria-current")).toBe("step");
    fireEvent.click(screen.getByRole("button", { name: /Items/ }));
    expect(onStepChange).toHaveBeenCalledWith("items");
    const bar = screen.getByRole("progressbar", { name: "Items decided" });
    expect(bar.getAttribute("aria-valuenow")).toBe("3");
    expect(bar.getAttribute("aria-valuemax")).toBe("5");
    expect(screen.getByText("3/5")).toBeTruthy();
    expect(screen.getByText("Rooms")).toBeTruthy();
    expect(screen.getByText("5")).toBeTruthy();
    expect(screen.getByText("1 without items")).toBeTruthy();
  });
});
