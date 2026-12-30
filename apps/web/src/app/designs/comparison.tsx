"use client";

import { useState } from "react";
import Image from "next/image";
import { ArrowUpRight, Monitor, Tablet, Smartphone } from "lucide-react";
import { designs } from "./study";
import styles from "./comparison.module.css";

const sizes = [
  { name: "Desktop", icon: Monitor, width: 1440, height: 900 },
  { name: "Tablet", icon: Tablet, width: 820, height: 1180 },
  { name: "Phone", icon: Smartphone, width: 390, height: 844 },
];
const descriptions = {
  folio: "Read a note beside the library index, then ask about that passage.",
  signal: "Trace an answer back to its source in a dedicated reading pane.",
  studio:
    "Pick an illustrated subject folder, then browse its notes in a list or grid.",
};

export function Comparison() {
  const [size, setSize] = useState(sizes[0]);
  return (
    <div className={styles.gallery}>
      <main className="wrap" data-view={size.name}>
        <header>
          <h1>
            IntelliArchive <span>/ Design options</span>
          </h1>
          <nav aria-label="Preview size">
            {sizes.map((device) => (
              <button
                key={device.name}
                aria-pressed={device === size}
                onClick={() => setSize(device)}
              >
                <device.icon size={18} strokeWidth={1.6} />
                {device.name}
              </button>
            ))}
          </nav>
        </header>
        <div className={styles.grid}>
          {designs.map(({ id, name }, i) => (
            <a key={id} href={"/designs/" + id}>
              <div>
                <Image
                  unoptimized
                  width={size.width}
                  height={size.height}
                  alt={name + " workspace on " + size.name.toLowerCase()}
                  src={"/designs/previews/" + id + "-" + size.width + ".webp"}
                />
              </div>
              <h2>
                <small>0{i + 1}</small>
                {name}
                <ArrowUpRight strokeWidth={1.6} />
              </h2>
              <p>{descriptions[id]}</p>
            </a>
          ))}
        </div>
        <footer>
          Open a design to try it. Use the palette button to switch layouts and
          keep your notes and bookmarks in this tab.
        </footer>
      </main>
    </div>
  );
}
