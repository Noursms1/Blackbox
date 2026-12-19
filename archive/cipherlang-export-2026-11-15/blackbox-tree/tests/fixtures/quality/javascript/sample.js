import * as fs from 'fs';

export class Service {
  constructor() {}

  run(n) {
    if (n) {
      return helper(n);
    }
    return 0;
  }
}

export function main() {
  return new Service().run(1);
}

function helper(x) {
  const fake = "function ghost() {}";
  return x * 2;
}

const arrow = (a) => a + 1;
