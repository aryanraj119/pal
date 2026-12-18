import "react";

declare module "react" {
  interface CSSProperties {
    [key: `--${string}`]: string | number | undefined;
  }

  interface HTMLAttributes<T> {
    bg?: string;
    tr?: string;
    "pt-inner"?: string;
    "pt-next"?: string;
    "fc-image-scrubbing"?: string;
    "fc-image-scrubbing-urls"?: string;
    "fc-image-scrubbing-end-point"?: string;
    "fc-image-scrubbing-total-frames"?: string;
    "fc-image-scrubbing-fps"?: string;
    "fc-image-scrubbing-fit"?: string;
    "fc-image-scrubbing-start-point"?: string;
  }
}
