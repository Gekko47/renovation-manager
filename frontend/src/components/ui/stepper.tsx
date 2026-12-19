import { cn } from "@/lib/utils";

export interface StepperStep {
  id: string;
  label: string;
}

interface StepperProps {
  steps: StepperStep[];
  current: string;
  onStepChange?: (id: string) => void;
  className?: string;
}

export function Stepper({
  steps,
  current,
  onStepChange,
  className,
}: StepperProps) {
  return (
    <ol
      aria-label="Steps"
      className={cn("flex flex-wrap items-center gap-2", className)}
    >
      {steps.map((step, index) => {
        const isCurrent = step.id === current;
        const content = (
          <>
            <span
              aria-hidden="true"
              className={cn(
                "inline-flex h-6 w-6 items-center justify-center rounded-full border text-caption font-semibold",
                isCurrent
                  ? "border-blueprint bg-blueprint text-surface"
                  : "border-edge bg-surface text-slate",
              )}
            >
              {index + 1}
            </span>
            <span>{step.label}</span>
          </>
        );
        const classes = cn(
          "inline-flex min-h-11 items-center gap-2 rounded-chip px-2 text-secondary",
          isCurrent ? "font-semibold text-ink" : "text-slate",
          onStepChange &&
            "hover:bg-blueprint-tint focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint focus-visible:ring-offset-2 focus-visible:ring-offset-surface",
        );
        return (
          <li key={step.id}>
            {onStepChange ? (
              <button
                type="button"
                aria-current={isCurrent ? "step" : undefined}
                className={classes}
                onClick={() => onStepChange(step.id)}
              >
                {content}
              </button>
            ) : (
              <span
                aria-current={isCurrent ? "step" : undefined}
                className={classes}
              >
                {content}
              </span>
            )}
          </li>
        );
      })}
    </ol>
  );
}
