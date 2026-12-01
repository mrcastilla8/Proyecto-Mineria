import { existsSync, mkdirSync, writeFileSync } from "node:fs";
const names = ["home", "md1", "md2", "md3", "md4"];
mkdirSync("src/lib", { recursive: true });
for (const name of names) mkdirSync(`src/features/${name}`, { recursive: true });
const found = names.filter(name => existsSync(`src/features/${name}/view.tsx`));
writeFileSync("src/lib/views.generated.ts", `// Generado. No editar.\nimport type { ComponentType } from 'react';\n${found.map(n => `import ${n} from '@/features/${n}/view';`).join("\n")}\nexport const views: Record<string, ComponentType | undefined> = {${found.join(",")}};\n`);
