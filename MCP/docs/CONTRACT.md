# Frontend Contract

This document summarizes the frontend stack and design rules.

## Stack

- **Framework:** vite-react-ts
- **TypeScript Strict:** true
- **Styling:** tailwind
- **Package Manager:** npm

## Section IDs

- **Required:** lp-root, lp-hero, lp-cta
- **Optional:** lp-features, lp-testimonials, lp-pricing, lp-faq, lp-footer
- **ID Prefix:** `lp-`

## Accessibility

- **Headings Order:** true
- **Contrast Minimum:** 4.5
- **ARIA Labels Required:** button, a, input

## Icon Policy

- Avoid generic AI iconography
- Prefer neutral icons
- Allowed libraries: lucide-react, heroicons

## Image Policy

- Local files only
- Alt text required
- Formats: png, jpg, webp, svg

## Motion & Animation

- **Scroll Motion:** reveal-on-scroll, staggered animations (100-150ms delay), parallax sutil (ratio 0.3-0.5)
- **Typewriter:** Apenas títulos principais (1 por página), word-by-word (120-200ms), cursor piscante
- **Wordmark:** Tipografia oversized no footer (8xl+, bold geométrica, opacity 10-20%)
