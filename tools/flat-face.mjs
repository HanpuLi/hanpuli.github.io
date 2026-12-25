// Some Chinese faces have no height when they are set upright, WenQuanYi Zen Hei on Linux among them. Flat is one of that
// kind, in 312 bytes: a box for every Chinese character, as wide as it is high in a line, and nothing at all in a column.
const FLAT='d09GMgABAAAAAAE4AAwAAAAAAtAAAADtAAEAAAAAAAAAAAAAAAAAAAAAAAAAAAAABmAAWAocNwE2AiQDBgsGAAQgBVcHIBckGAYbDwIAHge5OelaLumPZmLxUL/f7+zbi5iUwJCsMTQ8i1kohEqjBGrgT4dmCVmiWYiwT4/j5gm3IPPEM4lDzShOMIxPdxvDo06x2Y9+lVkL6hSmRmB+gSnv/3n1j7zyBACYBInEqBQdmvmMYhIlB/uv//989RcB2sAoIJjC+z8CVKAgUFAPKIAoGw1d9UtLV4tXQCD4mG1gs2PmuzGzBp/ra+2YLf/Pt5xEqkCwqK5Ztpxv4ioQWcOyQKUIUAEAoJgWIBQEqDQoUpQmoVHLHJV2Pad2/lSqteDMtjur9h26V+FGChHE118r80dewQAA';

// For page.addInitScript: the face is there before anything else, and `rule` says where it stands in.
export const withFlat=rule=>[([flat,rule])=>{
 document.fonts.add(new FontFace('Flat',Uint8Array.from(atob(flat),char=>char.charCodeAt(0))));
 const sheet=new CSSStyleSheet();sheet.replaceSync(rule);document.adoptedStyleSheets=[sheet];
},[FLAT,rule]];
