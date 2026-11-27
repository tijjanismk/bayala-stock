import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { Alert } from "@/components/ui/alert";
import { Table, TableBody, TableCell, TableRow } from "@/components/ui/table";

afterEach(cleanup);

function tableau(props: { "aria-labelledby"?: string }) {
  return (
    <Table {...props}>
      <TableBody>
        <TableRow>
          <TableCell>Ciment</TableCell>
        </TableRow>
      </TableBody>
    </Table>
  );
}

test("un tableau nommé est une région atteinte au clavier", () => {
  render(
    <>
      <h2 id="titre">Stock du site</h2>
      {tableau({ "aria-labelledby": "titre" })}
    </>,
  );

  const region = screen.getByRole("region", { name: "Stock du site" });
  expect(region.getAttribute("tabindex")).toBe("0");
});

test("un tableau sans nom n'est ni une région ni un arrêt du clavier", () => {
  const { container } = render(tableau({}));

  expect(screen.queryByRole("region")).toBeNull();
  expect(container.querySelector("[tabindex]")).toBeNull();
});

test.each([
  ["information", "status"],
  ["succes", "status"],
  ["attention", "alert"],
  ["refus", "alert"],
] as const)("un message %s a le rôle %s", (variant, role) => {
  render(<Alert variant={variant}>Livraison enregistrée</Alert>);

  expect(screen.getByRole(role).textContent).toBe("Livraison enregistrée");
});

test("un message sans variante (null) reste une information, en couleur", () => {
  render(<Alert variant={null}>Rien à livrer</Alert>);

  const message = screen.getByRole("status");
  expect(message.className).toContain("bg-bleu-pale");
  expect(message.className).toContain("text-bleu-fonce");
});
