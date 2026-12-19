export interface Shape {
  area(): number;
}

export namespace Geo {
  export function make(): Shape {
    return null;
  }
}

export abstract class Base {
  abstract compute(): number;
}

export class Circle extends Base {
  compute(): number {
    return 3;
  }
}
