import 'package:example/calculator.dart';
import 'package:test/test.dart';

void main() {
  late Calculator calc;

  setUp(() {
    calc = Calculator();
  });

  group('add', () {
    test('adds two positive numbers', () {
      expect(calc.add(2, 3), equals(5));
    });

    test('adds negative numbers', () {
      expect(calc.add(-1, -2), equals(-3));
    });

    test('adds zero', () {
      expect(calc.add(5, 0), equals(5));
    });
  });

  group('subtract', () {
    test('subtracts two numbers', () {
      expect(calc.subtract(10, 4), equals(6));
    });

    test('returns negative when result is negative', () {
      expect(calc.subtract(3, 7), equals(-4));
    });
  });

  group('multiply', () {
    test('multiplies two numbers', () {
      expect(calc.multiply(3, 4), equals(12));
    });

    test('multiplies by zero', () {
      expect(calc.multiply(5, 0), equals(0));
    });
  });

  group('divide', () {
    test('divides two numbers', () {
      expect(calc.divide(10, 2), equals(5));
    });

    test('throws on division by zero', () {
      expect(() => calc.divide(10, 0), throwsArgumentError);
    });

    test('returns fractional result', () {
      expect(calc.divide(7, 2), equals(3.5));
    });

    test('future feature', skip: 'not implemented yet', () {
      // placeholder for a future test
    });
  });

  test('slow operation', () async {
    await Future.delayed(Duration(seconds: 5));
    expect(calc.add(1, 1), equals(2));
  });
}
