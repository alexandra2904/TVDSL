import java.lang.reflect.Field;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.lang.reflect.Modifier;

/**
 * Запуск функции из скомпилированного модуля Funny.
 *   java -cp out:funny-runtime.jar:. FunnyRun <Класс> <функция> [аргументы]
 * Аргумент: целое (5, -3) или массив ([1,2,3], []).
 * Вывод: "RESULT <значение>" (кортеж -- в скобках) или "EXCEPTION <класс исключения>: <сообщение>" (код выхода 3).
 */
public final class FunnyRun {
    public static void main(String[] args) throws Exception {
        if (args.length < 2) {
            System.err.println("usage: FunnyRun <Class> <function> [args...]   |   FunnyRun <Class> -   (batch: lines 'function args...' from stdin)");
            System.exit(2);
        }
        Class<?> cls = Class.forName(args[0]);
        if (args[1].equals("-")) {                       // пакетный режим для тестов: один запуск JVM на много вызовов
            java.io.BufferedReader in = new java.io.BufferedReader(new java.io.InputStreamReader(System.in));
            String line;
            while ((line = in.readLine()) != null) {
                if (!line.trim().isEmpty()) {
                    System.out.println(call(cls, line.trim().split("\\s+")));
                }
            }
            return;
        }
        String[] rest = java.util.Arrays.copyOfRange(args, 1, args.length);
        String out = call(cls, rest);
        System.out.println(out);
        if (out.startsWith("EXCEPTION")) {
            System.exit(3);
        }
    }

    /** rest[0] -- имя функции, дальше аргументы; возвращает строку "RESULT ..." либо "EXCEPTION ...". */
    private static String call(Class<?> cls, String[] rest) throws Exception {
        Method target = null;
        for (Method m : cls.getMethods()) {
            if (m.getName().equals(rest[0]) && Modifier.isStatic(m.getModifiers())) {
                target = m;
            }
        }
        if (target == null) {
            return "ERROR no public static method " + rest[0];
        }
        Class<?>[] pts = target.getParameterTypes();
        if (pts.length != rest.length - 1) {
            return "ERROR expected " + pts.length + " arguments, got " + (rest.length - 1);
        }
        Object[] actual = new Object[pts.length];
        for (int i = 0; i < pts.length; i++) {
            actual[i] = parse(rest[i + 1], pts[i]);
        }
        try {
            return "RESULT " + show(target.invoke(null, actual));
        } catch (InvocationTargetException e) {
            Throwable t = e.getCause();
            return "EXCEPTION " + t.getClass().getName() + (t.getMessage() != null ? ": " + t.getMessage() : "");
        }
    }

    private static Object parse(String s, Class<?> type) {
        s = s.trim();
        if (type == int.class) {
            return Integer.valueOf(s);
        }
        String body = s.substring(1, s.length() - 1).trim();
        if (body.isEmpty()) {
            return ImmutableIntArray.of();
        }
        String[] parts = body.split(",");
        int[] data = new int[parts.length];
        for (int i = 0; i < parts.length; i++) {
            data[i] = Integer.parseInt(parts[i].trim());
        }
        return ImmutableIntArray.of(data);
    }

    private static String show(Object r) throws Exception {
        if (r instanceof Integer) {
            return r.toString();
        }
        if (r instanceof ImmutableIntArray) {
            ImmutableIntArray a = (ImmutableIntArray) r;
            StringBuilder sb = new StringBuilder("[");
            for (int i = 0; i < a.length(); i++) {
                sb.append(i > 0 ? ", " : "").append(a.get(i));
            }
            return sb.append("]").toString();
        }
        StringBuilder sb = new StringBuilder("(");
        if (r instanceof int[]) {
            int[] t = (int[]) r;
            for (int i = 0; i < t.length; i++) {
                sb.append(i > 0 ? ", " : "").append(t[i]);
            }
        } else {
            Field[] fs = r.getClass().getFields();
            for (int i = 0; i < fs.length; i++) {
                sb.append(i > 0 ? ", " : "").append(show(fs[i].get(r)));
            }
        }
        return sb.append(")").toString();
    }
}
