"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useForm } from "react-hook-form";

import { useSubmit } from "@/components/form-submit";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Sheet } from "@/components/ui/sheet";
import { Stepper } from "@/components/ui/stepper";
import {
  createProjectSchema,
  useCreateProject,
  type CreateProjectValues,
  type Project,
} from "@/features/projects";
import { RoomStarter } from "@/features/requirements";

import { browserRegion } from "../region";

const STEPS = [
  { id: "name", label: "Name" },
  { id: "money", label: "Money" },
  { id: "rooms", label: "Rooms" },
];
type Step = "name" | "money" | "rooms";

const HEADINGS: Record<Step, string> = {
  name: "What are you renovating?",
  money: "How do you want to see prices?",
  rooms: "Project created. Now add its rooms.",
};

/** New project in three short steps. Only the name is required. */
function NewProjectSteps() {
  const router = useRouter();
  const createProject = useCreateProject();
  const { error, submit } = useSubmit("Could not create the project.");
  const [step, setStep] = useState<Step>("name");
  const [projectId, setProjectId] = useState("");
  const [region] = useState(browserRegion);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const {
    register,
    handleSubmit,
    trigger,
    formState: { errors },
  } = useForm<CreateProjectValues>({
    resolver: zodResolver(createProjectSchema),
    defaultValues: { ...region, price_basis: "inclusive" },
  });

  // The button that was pressed is gone after a step change.
  const firstRender = useRef(true);
  useEffect(() => {
    if (firstRender.current) firstRender.current = false;
    else headingRef.current?.focus();
  }, [step]);

  const openRooms = (id: string) => router.push(`/projects/${id}/rooms`);

  function create(values: CreateProjectValues) {
    return submit(async () => {
      // Empty values are left out, so the server's defaults apply.
      const body = {
        name: values.name.trim(),
        address: values.address?.trim() || undefined,
        currency: values.currency?.trim().toUpperCase() || undefined,
        price_basis: values.price_basis || undefined,
        default_tax_rate: values.default_tax_rate || undefined,
        timezone: values.timezone?.trim() || undefined,
      } as unknown as Project;
      const created = await createProject.mutateAsync(body);
      setProjectId(created.id);
      setStep("rooms");
    });
  }

  return (
    <div className="space-y-4">
      <Stepper steps={STEPS} current={step} />
      <h3
        ref={headingRef}
        tabIndex={-1}
        className="text-row-title font-semibold text-ink focus:outline-none"
      >
        {HEADINGS[step]}
      </h3>
      {step === "rooms" ? (
        <>
          <RoomStarter
            projectId={projectId}
            framed={false}
            onDone={() => openRooms(projectId)}
          />
          <Button variant="ghost" onClick={() => openRooms(projectId)}>
            Skip for now
          </Button>
        </>
      ) : (
        <form
          noValidate
          className="space-y-4"
          onSubmit={(event) => {
            if (step === "name") {
              event.preventDefault();
              void trigger("name").then((ok) => ok && setStep("money"));
              return;
            }
            void handleSubmit(create)(event);
          }}
        >
          {step === "name" ? (
            <>
              <Field
                id="project-name"
                label="Project name"
                error={errors.name?.message}
              >
                <Input placeholder="Our house" {...register("name")} />
              </Field>
              <Field id="project-address" label="Address (optional)">
                <Input
                  autoComplete="street-address"
                  {...register("address")}
                />
              </Field>
            </>
          ) : (
            <>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <Field
                  id="project-currency"
                  label="Currency"
                  hint="Three letters, for example EUR."
                  error={errors.currency?.message}
                >
                  <Input
                    maxLength={3}
                    autoCapitalize="characters"
                    className="uppercase"
                    {...register("currency")}
                  />
                </Field>
                <Field
                  id="project-tax-rate"
                  label="Tax rate % (optional)"
                  hint="Your usual VAT or sales tax. Left empty, it is set to 20."
                  error={errors.default_tax_rate?.message}
                >
                  <Input
                    inputMode="decimal"
                    {...register("default_tax_rate")}
                  />
                </Field>
              </div>
              <Field
                id="project-price-basis"
                label="Show prices"
                hint="This and the currency are fixed once you add a price."
              >
                <Select {...register("price_basis")}>
                  <option value="inclusive">With tax</option>
                  <option value="exclusive">Without tax</option>
                </Select>
              </Field>
              <Field id="project-timezone" label="Time zone">
                <Input {...register("timezone")} />
              </Field>
            </>
          )}
          {error ? (
            <p role="alert" className="text-secondary font-medium text-danger">
              {error}
            </p>
          ) : null}
          <div className="flex flex-wrap justify-end gap-2">
            {step === "money" ? (
              <Button variant="ghost" onClick={() => setStep("name")}>
                Back
              </Button>
            ) : null}
            <Button type="submit" disabled={createProject.isPending}>
              {step === "name" ? "Next" : "Create project"}
            </Button>
          </div>
        </form>
      )}
    </div>
  );
}

export function NewProjectSheet({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <Sheet open={open} onOpenChange={onOpenChange} title="New project">
      <NewProjectSteps />
    </Sheet>
  );
}
