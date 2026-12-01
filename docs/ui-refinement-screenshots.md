# UI refinement screenshot review

Captured and inspected on 1 December 2026 using isolated synthetic databases. The before images serve the starting feature-branch commit `06fbda4`, archived locally without editing its source. After images show the completed refinement. Scenario records were created only in `.local/refinement-visual.sqlite3`; the user's `.local/supervision.sqlite3` was never opened for these captures.

## Before and after

| Area | Before · 1366×768 | After · 1366×768 | After · 1920×1080 |
|---|---|---|---|
| My work | [Before](screenshots/ui-refinement/before-my-work.png) | [Laptop](screenshots/ui-refinement/after-my-work-1366.png) | [Wide](screenshots/ui-refinement/after-my-work-1920.png) |
| Institution detail | [Before](screenshots/ui-refinement/before-institution.png) | [Laptop](screenshots/ui-refinement/after-institution-1366.png) | [Wide](screenshots/ui-refinement/after-institution-1920.png) |
| Risk-area indicators | [Before](screenshots/ui-refinement/before-risk-area.png) | [Laptop](screenshots/ui-refinement/after-risk-area-1366.png) | [Wide](screenshots/ui-refinement/after-risk-area-1920.png) |
| Concern detail | [Before](screenshots/ui-refinement/before-concern.png) | [Laptop](screenshots/ui-refinement/after-concern-1366.png) | [Wide](screenshots/ui-refinement/after-concern-1920.png) |
| RAM and exact evidence | [Before](screenshots/ui-refinement/before-ram.png) | [Laptop drawer](screenshots/ui-refinement/after-ram-1366.png) | [Wide side panel](screenshots/ui-refinement/after-ram-1920.png) |
| Review comparison | [Before](screenshots/ui-refinement/before-review.png) | [Laptop](screenshots/ui-refinement/after-review-1366.png) | [Wide](screenshots/ui-refinement/after-review-1920.png) |
| Action detail | [Before](screenshots/ui-refinement/before-action.png) | [Laptop](screenshots/ui-refinement/after-action-1366.png) | [Wide](screenshots/ui-refinement/after-action-1920.png) |
| Management | [Before](screenshots/ui-refinement/before-management.png) | [Laptop](screenshots/ui-refinement/after-management-1366.png) | [Wide](screenshots/ui-refinement/after-management-1920.png) |

The action example deliberately shows 2/3 items received, 1/3 accepted and 0/1 commitments verified. The RAM example retains all 24 sections as needing attention. These states demonstrate the distinctions; they do not create work in the existing user database. Missing approval dates remain explicitly unset. The selected review's rationale and evidence can also be inspected in the [laptop comparison content](screenshots/ui-refinement/after-review-content-1366.png) and [wide comparison content](screenshots/ui-refinement/after-review-content-1920.png).

## Other screens inspected

| Screen | 1366×768 | 1920×1080 |
|---|---|---|
| Institution register | [Laptop](screenshots/ui-refinement/after-institution-list-1366.png) | [Wide](screenshots/ui-refinement/after-institution-list-1920.png) |
| Concern queue | [Laptop](screenshots/ui-refinement/after-concern-queue-1366.png) | [Wide](screenshots/ui-refinement/after-concern-queue-1920.png) |
| Review queue | [Laptop](screenshots/ui-refinement/after-assessment-queue-1366.png) | [Wide](screenshots/ui-refinement/after-assessment-queue-1920.png) |
| Evidence library | [Laptop](screenshots/ui-refinement/after-evidence-1366.png) | [Wide](screenshots/ui-refinement/after-evidence-1920.png) |
| Action register | [Laptop](screenshots/ui-refinement/after-action-register-1366.png) | [Wide](screenshots/ui-refinement/after-action-register-1920.png) |
| Indicator/rule library | [Laptop](screenshots/ui-refinement/after-library-1366.png) | [Wide](screenshots/ui-refinement/after-library-1920.png) |
| About overview | [Laptop](screenshots/ui-refinement/after-overview-1366.png) | [Wide](screenshots/ui-refinement/after-overview-1920.png) |
| Architecture | [Laptop](screenshots/ui-refinement/after-architecture-1366.png) | [Wide](screenshots/ui-refinement/after-architecture-1920.png) |
| Coverage | [Laptop](screenshots/ui-refinement/after-coverage-1366.png) | [Wide](screenshots/ui-refinement/after-coverage-1920.png) |
| Scenarios | [Laptop](screenshots/ui-refinement/after-scenarios-1366.png) | [Wide](screenshots/ui-refinement/after-scenarios-1920.png) |

Actual PNGs were reviewed for hierarchy, clipping, alignment, line wrapping, table scrolling and readable controls. Corrections included focused action detail, compact portfolio context, aligned queue filters, intact status labels, contained wide tables, structured-import spacing and a review comparison placed near its selected work. Page/main overflow measurements match each viewport; intentional table scrolling remains inside labelled keyboard-focusable regions.

Narrow layouts were inspected at 390px and 683px CSS widths, including evidence library/import/viewer and action register/detail. See the [390px evidence modal](screenshots/ui-refinement/after-evidence-viewer-390.png), [683px evidence library](screenshots/ui-refinement/after-evidence-library-683.png) and [683px action detail](screenshots/ui-refinement/after-action-detail-683.png). The narrow viewer uses an inert-background modal with keyboard trapping and focus restoration. Chrome's native zoom shortcut had no effect in the available automated headless environment; 683px reflow is recorded as a responsive check, not actual 200% zoom. Native browser zoom and a screen-reader audit remain manual checks on the target machine.

See [verification](verification.md) for executed checks and [screen map](ui-screen-map.md) for safe reproduction and editing entry points.
