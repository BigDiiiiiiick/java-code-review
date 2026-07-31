package com.example.test;

import com.example.mapper.UserMapper;
import java.util.List;
import java.util.ArrayList;

/**
 * 这个类故意包含多处代码规范问题，用于测试检查器
 */
public class SampleBad {

    public void tooManyParams(int a, int b, int c, int d, int e, int f) {
        // 参数过多 - 应触发 too_many_params
        System.out.println("too many params");  // 应触发 system_out_print
    }

    public String returnNullExample(boolean flag) {
        if (flag) {
            return "ok";
        }
        return null;  // 应触发 return_null
    }

    public void emptyCatchExample() {
        try {
            int x = 1 / 0;
        }
        catch (Exception e) {
        }
    }

    public void hardcodedExample() {
        int[] arr = new int[ 3000 ];  // 硬编码数值 - 应触发 hardcoded_value
        String url = "http://example.com/api/v1/very-long-hardcoded-string";
    }

    // 方法名应以小写开头
    public void BadMethodName() {  // 应触发 method_name_violation
    }

    // 以下是注释掉的代码
    // public void oldMethod1() {
    //     return;
    // }
    // public void oldMethod2() {
    //     throw new RuntimeException("old");
    // }

    private String sb;  // 变量名过短 - 不在排除列表中，应触发 variable_name_issue
    private String xy;  // 变量名过短 - 应触发 variable_name_issue
}
