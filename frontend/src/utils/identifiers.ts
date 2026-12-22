export function inferEntityKind(humanId: string): string {
  if (humanId.startsWith("SUP-")) return "Supply";
  if (humanId.startsWith("DB")) return "Distribution Board";
  if (humanId.startsWith("MCB-")) return "MCB";
  if (humanId.startsWith("FLT-")) return "Fault";
  if (humanId.includes("-S")) return "Sensor";
  if (humanId.includes("-X")) return "Actuator";
  if (humanId.includes("-A")) return "Appliance";
  if (humanId.includes("-C")) return "Circuit";
  if (humanId.startsWith("R")) return "Room";
  return "Entity";
}
