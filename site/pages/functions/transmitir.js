import { entra } from "../../src/porta.js";

export const onRequest = ({ request, env }) => entra(request, env);
