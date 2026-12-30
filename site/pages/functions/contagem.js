import { contagem } from "../../src/porta.js";

export const onRequest = ({ request, env }) => contagem(request, env);
