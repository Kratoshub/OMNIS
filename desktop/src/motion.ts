export const spatialEase = [0.22, 1, 0.36, 1] as const;

export const spatialSpring = {
  type: "spring" as const,
  stiffness: 340,
  damping: 32,
  mass: 0.9,
};

export const motionTransition = {
  duration: 0.36,
  ease: spatialEase,
};

/**
 * Signature OMNIS v2 Spatial Page Transition:
 * Subtle depth zoom + crystalline de-blur + gentle vertical settle
 * Paired with shared-element Core morph (layoutId="omnis-living-core")
 */
export const spatialPageVariants = {
  initial: {
    opacity: 0,
    y: 14,
    scale: 0.988,
    filter: "blur(6px)",
  },
  animate: {
    opacity: 1,
    y: 0,
    scale: 1,
    filter: "blur(0px)",
    transition: {
      duration: 0.38,
      ease: spatialEase,
    },
  },
  exit: {
    opacity: 0,
    y: -10,
    scale: 0.992,
    filter: "blur(4px)",
    transition: {
      duration: 0.22,
      ease: spatialEase,
    },
  },
};

export const glassCardVariants = {
  initial: { opacity: 0, y: 10, scale: 0.985 },
  animate: {
    opacity: 1,
    y: 0,
    scale: 1,
    transition: { duration: 0.32, ease: spatialEase },
  },
  exit: {
    opacity: 0,
    y: -6,
    scale: 0.99,
    transition: { duration: 0.18, ease: spatialEase },
  },
};

export const staggerContainer = {
  initial: {},
  animate: {
    transition: {
      staggerChildren: 0.045,
      delayChildren: 0.04,
    },
  },
};

export const drawerSlideVariants = {
  initial: { opacity: 0, x: 32, scale: 0.98 },
  animate: {
    opacity: 1,
    x: 0,
    scale: 1,
    transition: { duration: 0.32, ease: spatialEase },
  },
  exit: {
    opacity: 0,
    x: 28,
    scale: 0.985,
    transition: { duration: 0.2, ease: spatialEase },
  },
};
