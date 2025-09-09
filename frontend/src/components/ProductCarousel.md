# ProductCarousel Component

## Auto-Scroll Feature

The ProductCarousel now includes an intuitive auto-scroll feature that activates when you move your mouse near the edges of the carousel.

### How it works:

1. **Hover Detection**: When you move your mouse within 100 pixels of the left or right edge of the carousel, auto-scrolling activates
2. **Smooth Scrolling**: Products scroll smoothly in the direction of your mouse position
3. **Progressive Speed**: Scrolling starts slow and gradually increases for a natural feel
4. **Visual Feedback**: 
   - Subtle gradient overlays appear on the edges when scrolling is possible
   - Cursor changes to indicate active scrolling
   - Arrow icons show the scroll direction

### Features:

- ✅ **Automatic activation** when mouse approaches edges
- ✅ **Smooth acceleration** for natural scrolling feel  
- ✅ **Visual indicators** for scroll zones
- ✅ **Responsive design** works on desktop and tablet
- ✅ **Accessibility** maintains keyboard navigation
- ✅ **Performance optimized** with proper cleanup

### Usage:

```tsx
<ProductCarousel 
  products={products}
  onProductSelect={handleProductSelect}
  className="my-4"
/>
```

### Mouse Interaction:

- **Left Edge (100px)**: Auto-scroll left when products are available to the left
- **Right Edge (100px)**: Auto-scroll right when products are available to the right  
- **Center Area**: No auto-scrolling, normal interaction
- **Mouse Leave**: Auto-scrolling stops immediately

### Fallback Navigation:

- **Desktop**: Manual navigation buttons remain available
- **Mobile**: Touch/swipe scrolling continues to work
- **Keyboard**: Tab navigation through products still functional

The auto-scroll feature enhances the user experience by making product browsing more intuitive and effortless.