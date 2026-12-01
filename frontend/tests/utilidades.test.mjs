// QA-004: pruebas del frontend del Administrador sin dependencias nuevas (node --test + TypeScript nativo de Node 22).
// Cubren la conversión de unidades que usan los ajustes e inventario y los formatos visibles.
import assert from "node:assert/strict";
import { test } from "node:test";
import { aUnidadBase, cantidadVisible, unidadesEntrada } from "../src/utils/unidades.ts";
import { formatearDuracion, formatearEscenario } from "../src/utils/fechas.ts";
import { decimalLegible, etiquetaDato } from "../src/utils/etiquetas.ts";

test("convierte a la unidad base sin errores de coma flotante", () => {
  assert.equal(aUnidadBase("0,5", "kg", "g"), "500");
  assert.equal(aUnidadBase("1.234", "kg", "g"), "1234");
  assert.equal(aUnidadBase("0.001", "kg", "g"), "1");
  assert.equal(aUnidadBase("250", "ml", "l"), "0.25");
  assert.equal(aUnidadBase("12", "g", "g"), "12");
  assert.equal(aUnidadBase("-1,5", "l", "ml"), "-1500");
  assert.equal(aUnidadBase("0,1", "l", "ml"), "100");
});

test("rechaza unidades ajenas y texto no numérico", () => {
  assert.throws(() => aUnidadBase("1", "l", "g"), /no corresponde/);
  assert.throws(() => aUnidadBase("1", "kg", "unidad"), /no corresponde/);
  assert.throws(() => aUnidadBase("1e3", "kg", "g"), /cantidad numérica/);
  assert.throws(() => aUnidadBase("", "g", "g"), /cantidad numérica/);
  assert.deepEqual(unidadesEntrada("g"), ["kg", "g"]);
  assert.deepEqual(unidadesEntrada("unidad"), ["unidad"]);
});

test("muestra cantidades grandes en kg o L y sin ceros sobrantes", () => {
  assert.equal(cantidadVisible("120000.000", "g"), "120 kg");
  assert.equal(cantidadVisible("1500", "ml"), "1,5 L");
  assert.equal(cantidadVisible("999", "g"), "999 g");
  assert.equal(cantidadVisible("240.000", "unidad"), "240 u.");
  assert.equal(cantidadVisible(null, "g"), "No disponible");
});

test("fechas de escenario y duraciones sin conversión de zona", () => {
  assert.equal(formatearEscenario("2022-08-24"), "24/08/2022");
  assert.equal(formatearEscenario("2022-08-24T17:15:00"), "24/08/2022 17:15");
  assert.equal(formatearEscenario(null), "Sin fecha");
  assert.equal(formatearDuracion("2026-11-30T10:00:00Z", "2026-11-30T10:01:05Z"), "1 min 5 s");
  assert.equal(formatearDuracion("2026-11-30T10:00:00Z", null), "En curso");
  assert.equal(formatearDuracion("2026-11-30T10:00:05Z", "2026-11-30T10:00:00Z"), "Sin dato");
});

test("etiquetas y decimales legibles", () => {
  assert.equal(etiquetaDato("FALLIDA"), "Requiere revisión");
  assert.equal(etiquetaDato("ESTADO_NUEVO"), "estado nuevo");
  assert.equal(decimalLegible("12.500"), "12,5");
  assert.equal(decimalLegible("3.000"), "3");
});
