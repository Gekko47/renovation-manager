"use client";

import {
  ArrowLeft,
  CalendarRange,
  Camera,
  CircleUser,
  ClipboardList,
  Ellipsis,
  Folder,
  History,
  LayoutDashboard,
  LayoutGrid,
  LogOut,
  MapPinCheck,
  Menu as MenuIcon,
  Package,
  Plus,
  ScanBarcode,
  ScanText,
  Search,
  Settings,
  SlidersHorizontal,
  Store,
  Users,
  Wallet,
  X,
} from "lucide-react";
import { useState, type ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ChipGroup } from "@/components/ui/chip-group";
import { Combobox } from "@/components/ui/combobox";
import { Dialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ListRow, RowGroup } from "@/components/ui/list-row";
import {
  Menu,
  MenuContent,
  MenuItem,
  MenuLabel,
  MenuSeparator,
  MenuTrigger,
} from "@/components/ui/menu";
import { PageContainer } from "@/components/ui/page-container";
import { PageHeader } from "@/components/ui/page-header";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import { Progress } from "@/components/ui/progress";
import { Select } from "@/components/ui/select";
import { Sheet } from "@/components/ui/sheet";
import { Stat } from "@/components/ui/stat";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { StatusChip } from "@/components/ui/status-chip";
import { Stepper } from "@/components/ui/stepper";
import { Swatch } from "@/components/ui/swatch";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { ToastProvider, useToast } from "@/components/ui/toast";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import {
  OPTION_STATUS_VALUES,
  REQUIREMENT_STATUS_VALUES,
  ROOM_TYPE_SWATCHES,
  ROOM_TYPE_VALUES,
} from "@/lib/ui/tone";

const PALETTE = [
  { name: "plaster", hex: "#F2F4F3", role: "Page background" },
  { name: "surface", hex: "#FFFFFF", role: "Sheets, rows, fields" },
  { name: "ink", hex: "#17212B", role: "Body text, icons" },
  { name: "slate", hex: "#52606D", role: "Secondary text" },
  { name: "line", hex: "#D5DCE0", role: "Decorative dividers" },
  { name: "edge", hex: "#76848F", role: "Control borders" },
  { name: "blueprint", hex: "#1F4E79", role: "Primary actions, links" },
  { name: "blueprint-hover", hex: "#173E63", role: "Pressed and hover" },
  { name: "blueprint-tint", hex: "#E3EDF6", role: "Selected row, info chip" },
  { name: "tape", hex: "#F5B82E", role: "Add and capture fill only" },
  { name: "tape-hover", hex: "#E9A912", role: "Add and capture hover" },
  { name: "sage", hex: "#256B49", role: "Approved, delivered, success" },
  { name: "sage-tint", hex: "#E3F1EA", role: "Success tint" },
  { name: "rust", hex: "#9C4616", role: "Needs attention" },
  { name: "rust-tint", hex: "#F8E9DE", role: "Attention tint" },
  { name: "danger", hex: "#B3261E", role: "Errors, destructive" },
  { name: "danger-tint", hex: "#FBE7E5", role: "Error tint" },
];

const ICONS = [
  { label: "Rooms", Icon: LayoutGrid },
  { label: "Renovation items", Icon: ClipboardList },
  { label: "Stores", Icon: Store },
  { label: "Store visits", Icon: MapPinCheck },
  { label: "Budget", Icon: Wallet },
  { label: "Orders", Icon: Package },
  { label: "Schedules", Icon: CalendarRange },
  { label: "Overview", Icon: LayoutDashboard },
  { label: "Files", Icon: Folder },
  { label: "Members", Icon: Users },
  { label: "Settings", Icon: Settings },
  { label: "Audit log", Icon: History },
  { label: "Account", Icon: CircleUser },
  { label: "Sign out", Icon: LogOut },
  { label: "Add", Icon: Plus },
  { label: "Camera", Icon: Camera },
  { label: "Scan card", Icon: ScanText },
  { label: "Barcode", Icon: ScanBarcode },
  { label: "Menu", Icon: MenuIcon },
  { label: "Close", Icon: X },
  { label: "Back", Icon: ArrowLeft },
  { label: "More", Icon: Ellipsis },
  { label: "Search", Icon: Search },
  { label: "Filter", Icon: SlidersHorizontal },
];

function Section({
  id,
  title,
  children,
}: {
  id: string;
  title: string;
  children: ReactNode;
}) {
  return (
    <section aria-labelledby={id} className="space-y-4">
      <h2
        id={id}
        className="text-section-title font-[620] [font-stretch:106%] text-ink"
      >
        {title}
      </h2>
      {children}
    </section>
  );
}

function GalleryContent() {
  const [dialogOpen, setDialogOpen] = useState(false);
  const [sheetOpen, setSheetOpen] = useState(false);
  const [roomChoice, setRoomChoice] = useState("kitchen");
  const [roomTypes, setRoomTypes] = useState<string[]>(["kitchen"]);
  const [comboRoom, setComboRoom] = useState("kitchen");
  const [step, setStep] = useState("store");
  const { showToast } = useToast();

  return (
    <main id="main-content" tabIndex={-1} className="focus:outline-none">
      <PageContainer size="standard" className="space-y-10">
        <PageHeader
          title="Design gallery"
          subtitle="U1 review checkpoint for the accepted palette, typography, icons and primitives."
        />

        <Section id="gallery-colour" title="Colour tokens">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {PALETTE.map((token) => (
              <div
                key={token.name}
                className="flex min-w-0 items-center gap-3 rounded-card border border-line bg-surface p-3"
              >
                <span
                  aria-hidden="true"
                  className="h-10 w-10 shrink-0 rounded-field border border-line"
                  style={{ backgroundColor: token.hex }}
                />
                <span className="min-w-0">
                  <span className="block text-secondary font-semibold text-ink">
                    {token.name}
                  </span>
                  <span className="block truncate text-caption text-slate">
                    {token.hex} — {token.role}
                  </span>
                </span>
              </div>
            ))}
          </div>
        </Section>

        <Section id="gallery-type" title="Typography">
          <div className="space-y-4 rounded-card border border-line bg-surface p-5">
            <p className="text-page-title font-[650] [font-stretch:112%] text-ink">
              Page title 26/30, 32/36
            </p>
            <p className="text-section-title font-[620] [font-stretch:106%] text-ink">
              Section title 20/26
            </p>
            <p className="text-row-title font-semibold text-ink">
              Item and row title 16/22
            </p>
            <p className="max-w-[68ch] text-body text-ink">
              Body and inputs 16/24. One family, Archivo variable with width and
              weight axes, self-hosted with font-src self.
            </p>
            <p className="text-secondary text-slate">
              Secondary 14/20 for supporting detail.
            </p>
            <p className="text-caption text-slate">
              Caption 12/16 for non-essential detail.
            </p>
            <p className="numeric text-body text-ink">
              Numerals: 1,234.50 · 2026-12-19 · 12.5 m²
            </p>
          </div>
        </Section>

        <Section id="gallery-icons" title="Navigation icons">
          <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
            {ICONS.map(({ label, Icon }) => (
              <li
                key={label}
                className="flex min-w-0 items-center gap-2 rounded-field border border-line bg-surface px-3 py-2 text-secondary text-ink"
              >
                <Icon
                  aria-hidden="true"
                  className="h-6 w-6 shrink-0 text-blueprint"
                  strokeWidth={1.75}
                />
                <span className="truncate">{label}</span>
              </li>
            ))}
          </ul>
        </Section>

        <Section id="gallery-status" title="Status tones and room swatches">
          <div className="space-y-4 rounded-card border border-line bg-surface p-5">
            <div className="flex flex-wrap gap-2">
              {REQUIREMENT_STATUS_VALUES.map((status) => (
                <StatusChip key={status} status={status} />
              ))}
            </div>
            <div className="flex flex-wrap gap-2">
              {OPTION_STATUS_VALUES.map((status) => (
                <StatusChip key={status} kind="option" status={status} />
              ))}
            </div>
            <div className="flex flex-wrap gap-2">
              {ROOM_TYPE_VALUES.map((roomType) => (
                <Swatch key={roomType} roomType={roomType} />
              ))}
            </div>
            <p className="text-secondary text-slate">
              {ROOM_TYPE_SWATCHES.kitchen.hex} sage swatch for a kitchen; swatch
              derives from RoomType only.
            </p>
          </div>
        </Section>

        <Section id="gallery-buttons" title="Buttons and badges">
          <div className="flex flex-wrap items-center gap-3 rounded-card border border-line bg-surface p-5">
            <Button>Primary action</Button>
            <Button variant="add">
              <Plus aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
              Add room
            </Button>
            <Button variant="secondary">Secondary</Button>
            <Button variant="ghost">Ghost</Button>
            <Button variant="destructive">Delete</Button>
            <Button size="compact" variant="secondary">
              Compact
            </Button>
            <Button disabled>Disabled</Button>
            <Button iconOnly aria-label="Add item">
              <Plus aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
            </Button>
            <Badge>Neutral</Badge>
            <Badge variant="blueprint">Comparing</Badge>
            <Badge variant="sage">Approved</Badge>
            <Badge variant="rust">Needs you</Badge>
            <Badge variant="danger">Error</Badge>
          </div>
        </Section>

        <Section id="gallery-forms" title="Fields, selects and chip groups">
          <div className="grid gap-5 rounded-card border border-line bg-surface p-5 md:grid-cols-2">
            <Field
              id="gallery-room-name"
              label="Room name"
              hint="Shown on the schedule."
              required
            >
              <Input placeholder="Kitchen" />
            </Field>
            <Field
              id="gallery-notes"
              label="Internal notes"
              error="Keep this under 200 characters."
            >
              <Textarea placeholder="Notes for the project team" />
            </Field>
            <Field
              id="gallery-select"
              label="Room type"
              hint="Short fixed list uses a native select."
            >
              <Select defaultValue="kitchen">
                <option value="kitchen">Kitchen</option>
                <option value="bathroom">Bathroom</option>
                <option value="bedroom">Bedroom</option>
              </Select>
            </Field>
            <Combobox
              id="gallery-combobox"
              label="Searchable room"
              options={ROOM_TYPE_VALUES.map((value) => ({
                value,
                label: ROOM_TYPE_SWATCHES[value].label,
              }))}
              value={comboRoom}
              onValueChange={setComboRoom}
              hint="Opens as a bottom sheet under 768 px."
            />
            <ChipGroup
              label="Room type"
              options={[
                { value: "kitchen", label: "Kitchen" },
                { value: "bathroom", label: "Bathroom" },
                { value: "bedroom", label: "Bedroom" },
              ]}
              value={roomChoice}
              onChange={setRoomChoice}
            />
            <ChipGroup
              label="Work types"
              multiple
              options={[
                { value: "kitchen", label: "Kitchen" },
                { value: "bathroom", label: "Bathroom" },
                { value: "bedroom", label: "Bedroom" },
              ]}
              values={roomTypes}
              onChange={setRoomTypes}
            />
            <div className="space-y-1.5">
              <Label htmlFor="gallery-plain-input">Plain input</Label>
              <Input id="gallery-plain-input" defaultValue="16 px input text" />
            </div>
          </div>
        </Section>

        <Section id="gallery-overlays" title="Overlays and feedback">
          <div className="flex flex-wrap items-center gap-3 rounded-card border border-line bg-surface p-5">
            <Dialog
              open={dialogOpen}
              onOpenChange={setDialogOpen}
              trigger={<Button variant="secondary">Open dialog example</Button>}
              title="Revoke this member's access?"
              description="The member will immediately lose access."
              footer={
                <>
                  <Button
                    variant="secondary"
                    onClick={() => setDialogOpen(false)}
                  >
                    Cancel
                  </Button>
                  <Button
                    variant="destructive"
                    onClick={() => setDialogOpen(false)}
                  >
                    Revoke access
                  </Button>
                </>
              }
            >
              <p className="text-secondary text-ink">
                Focus stays trapped inside, Escape closes, and focus returns to
                the trigger.
              </p>
            </Dialog>

            <Sheet
              open={sheetOpen}
              onOpenChange={setSheetOpen}
              trigger={<Button variant="secondary">Open sheet example</Button>}
              title="Add room"
              description="Bottom sheet under 768 px, centred dialog above it."
              footer={
                <>
                  <Button
                    variant="secondary"
                    onClick={() => setSheetOpen(false)}
                  >
                    Cancel
                  </Button>
                  <Button onClick={() => setSheetOpen(false)}>Add room</Button>
                </>
              }
            >
              <Field id="gallery-sheet-name" label="Room name" required>
                <Input placeholder="Kitchen" />
              </Field>
            </Sheet>

            <Menu>
              <MenuTrigger asChild>
                <Button variant="secondary">Open menu example</Button>
              </MenuTrigger>
              <MenuContent>
                <MenuLabel>Room actions</MenuLabel>
                <MenuItem>Edit room</MenuItem>
                <MenuItem>Add renovation item</MenuItem>
                <MenuSeparator />
                <MenuItem>Archive room</MenuItem>
              </MenuContent>
            </Menu>

            <Popover>
              <PopoverTrigger asChild>
                <Button variant="secondary">Open popover example</Button>
              </PopoverTrigger>
              <PopoverContent>
                <p className="text-secondary text-ink">
                  Popover content sits above the page and closes on Escape.
                </p>
              </PopoverContent>
            </Popover>

            <TooltipProvider>
              <Tooltip>
                <TooltipTrigger asChild>
                  <Button variant="secondary">Show tooltip example</Button>
                </TooltipTrigger>
                <TooltipContent>Helpful hint for the control</TooltipContent>
              </Tooltip>
            </TooltipProvider>

            <Button
              variant="secondary"
              onClick={() =>
                showToast({
                  message: "Room added",
                  actionLabel: "View",
                  onAction: () => undefined,
                })
              }
            >
              Show toast example
            </Button>
          </div>
        </Section>

        <Section id="gallery-tabs" title="Tabs">
          <Tabs defaultValue="items">
            <TabsList aria-label="Gallery tabs">
              <TabsTrigger value="items">Items</TabsTrigger>
              <TabsTrigger value="files">Photos and files</TabsTrigger>
              <TabsTrigger value="notes">Notes</TabsTrigger>
            </TabsList>
            <TabsContent value="items">
              <p className="text-secondary text-ink">Items tab content.</p>
            </TabsContent>
            <TabsContent value="files">
              <p className="text-secondary text-ink">
                Photos and files tab content.
              </p>
            </TabsContent>
            <TabsContent value="notes">
              <p className="text-secondary text-ink">Notes tab content.</p>
            </TabsContent>
          </Tabs>
        </Section>

        <Section id="gallery-rows" title="Rows, cards, progress and stats">
          <div className="grid gap-4 md:grid-cols-2">
            <RowGroup aria-label="Sample rooms">
              <ListRow
                leading={<Swatch roomType="kitchen" />}
                title="Kitchen"
                subtitle="4 of 6 items decided"
                trailing={
                  <Progress value={4} max={6} label="Kitchen progress" />
                }
              />
              <ListRow
                title="Bathroom"
                subtitle="Needs a decision"
                trailing={<StatusChip status="awaiting_decision" />}
              />
              <ListRow title="Hallway" subtitle="No room swatch yet" />
            </RowGroup>
            <div className="space-y-4">
              <Card>
                <p className="text-row-title font-semibold text-ink">Card</p>
                <p className="mt-1 text-secondary text-slate">
                  Only for image entities and dashboards.
                </p>
              </Card>
              <Card className="flex flex-wrap gap-6">
                <Stat label="Rooms" value="5" hint="1 without items" />
                <Stat label="Items decided" value="12/18" hint="67% complete" />
              </Card>
              <Stepper
                steps={[
                  { id: "store", label: "Store" },
                  { id: "items", label: "Items" },
                  { id: "room", label: "Room" },
                ]}
                current={step}
                onStepChange={setStep}
              />
            </div>
          </div>
        </Section>

        <Section id="gallery-states" title="States">
          <div className="grid gap-4 md:grid-cols-3">
            <EmptyState
              title="No rooms yet"
              message="Add the first room to start planning."
              action={<Button variant="add">Add room</Button>}
            />
            <LoadingState label="Loading rooms…" />
            <ErrorState message="Couldn't load the room. Check your connection and try again." />
          </div>
        </Section>
      </PageContainer>
    </main>
  );
}

export function DesignGallery() {
  return (
    <ToastProvider>
      <GalleryContent />
    </ToastProvider>
  );
}
